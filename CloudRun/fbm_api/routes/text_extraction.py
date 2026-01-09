import json
import traceback
from typing import Any, Dict, List

from config import get_settings
from fastapi import APIRouter, status
from logging_config import log_default, log_error
from models import (
    DocAITextExtractionRequest,
    Example,
    GeminiTextExtractionRequest,
    GeminiTextExtractionResponse,
    StructuredOutputDict,
    TextExtractionRequest,
    TextExtractionResponse,
    BloomreachRequest,
    clean_text
)
from routes.docai_text_extraction import _perform_text_extraction
from routes.gemini_text_extraction import multi_gemini_request_call
from routes.bloomreach import _bloomreach_route
from services import DocAIMetadataClient, FirestoreClass, GCSFileManager
from utils import (
    get_destination_folder_and_exception_type,
    get_path_and_file_name,
    parse_gcs_uri,
)

settings = get_settings()
router = APIRouter()


def get_bloomreach_value(json_gcs_uri: str, query_field: str):
    # Get the bloomreach values for the lines table

    bloomreach_request = BloomreachRequest(
        header_json_gcs_uri=json_gcs_uri, query=query_field
    )

    bloomreach_values = _bloomreach_route(bloomreach_request=bloomreach_request)

    if isinstance(bloomreach_values, dict):
        return bloomreach_values
    else:
        return bloomreach_values.model_dump()


def get_document_bloomreach_values(document_obj: dict, json_gcs_uri: str, firestore_id: str):
    """
    Overview:
        Loop through the extracted data and get the bloom reach values for eahc line item

    """

    doc_ai_client = DocAIMetadataClient(
        project_id=settings.DOCAI_PROJECT_ID,
        location=settings.LOCATION,
    )

    for entity in document_obj["extraction"]["document_entities"]:
        # Define line item id for if we update the line item
        line_item_id = entity["id"]

        if entity["type_"] == "line_items":
            for line_item_entity in entity["properties"]:

                bloomreach_SKU_values = None
                bloomreach_Description_values = None
                item_number_value = None
                description_value = None

                if "customer_Item_Description" == line_item_entity["type_"]:

                    description_value = line_item_entity["content"]

                    log_default(
                        log_message="Bloomreach Description Input",
                        json_payload=json.dumps({
                            "description_value": description_value,
                            "json_gcs_uri": json_gcs_uri,
                            "firestore_id": firestore_id
                        }),
                    )

                    bloomreach_Description_values = get_bloomreach_value(
                        json_gcs_uri=json_gcs_uri,
                        query_field=clean_text(description_value),
                    )

                    log_default(
                        log_message="Bloomreach Description Output",
                        json_payload=json.dumps({
                            "description_value": description_value,
                            "bloomreach_Description_values": bloomreach_Description_values,
                            "firestore_id": firestore_id
                        }),
                    )

                    document_obj["extraction"]["document_entities"] = (
                        doc_ai_client.append_entity_to_line_item(
                            document_obj_entities=document_obj["extraction"][
                                "document_entities"
                            ],
                            line_item_id=line_item_id,
                            entity_name="bloomreach_Description",
                            entity_value=bloomreach_Description_values.get("skus", []),
                            confidence="Bloomreach API",
                        )
                    )

                if "customer_Item_Number" == line_item_entity["type_"]:

                    item_number_value = line_item_entity["content"]

                    if item_number_value.lower().startswith('fbm'):
                        item_number_value = item_number_value[3:]
                    elif item_number_value.lower().endswith('fbm'):
                        item_number_value = item_number_value[:-3]

                    bloomreach_SKU_values = get_bloomreach_value(
                        json_gcs_uri=json_gcs_uri, query_field=item_number_value
                    )

                    document_obj["extraction"]["document_entities"] = (
                        doc_ai_client.append_entity_to_line_item(
                            document_obj_entities=document_obj["extraction"][
                                "document_entities"
                            ],
                            line_item_id=line_item_id,
                            entity_name="bloomreach_SKU",
                            entity_value=bloomreach_SKU_values.get("skus", []),
                            confidence="Bloomreach API",
                        )
                    )

                log_default(
                    log_message="Bloomreach SKU and Description",
                    json_payload=json.dumps({
                        "bloomreach_SKU_values": bloomreach_SKU_values,
                        "bloomreach_Description_values": bloomreach_Description_values,
                        "item_number_value": item_number_value,
                        "description_value": description_value,
                        "firestore_id": firestore_id
                    }),
                )

    return document_obj


def create_gemini_extraction_requests(
    gcs_uri: str, extracted_data: dict, gemini_extraction_config: dict
):
    """
    Args:
        extracted_data (dict): The extracted data from the DocAI text extraction.
        gemini_extraction_config (dict): The configuration for the Gemini extraction.

    Returns:
        List[GeminiTextExtractionRequest]: List of GeminiTextExtractionRequest objects.
    """
    gemini_requests = []

    for config_key in gemini_extraction_config.keys():

        gemini_fields = gemini_extraction_config[config_key]["fields"]
        for field in gemini_fields:
            request_payload = {
                "gcs_uri": gcs_uri,
                "doc_ai_ocr_text": extracted_data["extraction"]["document_text"],
                "doc_ai_entities": extracted_data["extraction"]["document_entities"],
                "multimodal": gemini_extraction_config[config_key]["multimodal"],
                "structured_output_dict": StructuredOutputDict(
                    doc_ai_field_name=field,
                    system_instructions=gemini_extraction_config[config_key][
                        "system_instructions"
                    ],
                    examples=[
                        Example(input=example["input"], output=example["output"])
                        for example in gemini_extraction_config[config_key]["examples"]
                    ],
                    response_schema=gemini_extraction_config[config_key][
                        "response_schema"
                    ],
                    response_mime_type=gemini_extraction_config[config_key][
                        "response_mime_type"
                    ],
                    input_prefix=gemini_extraction_config[config_key]["input_prefix"],
                ),
            }

            gemini_requests.append(GeminiTextExtractionRequest(**request_payload))

    return gemini_requests


def update_extracted_data_with_gemini_response(
    extracted_data: dict,
    gemini_responses: List[GeminiTextExtractionResponse],
    docai_client: DocAIMetadataClient,
    firestore_id: str,
):
    """
    Args:
        extracted_data (dict): The extracted data from the DocAI text extraction.
        gemini_responses (List[GeminiTextExtractionResponse]): List of GeminiTextExtractionResponse objects.

    Returns:
        dict: The updated extracted data.
    """
    for gemini_output in gemini_responses:

        if isinstance(gemini_output, GeminiTextExtractionResponse):
            gemini_output = gemini_output.model_dump()

        if gemini_output["status"] == "failed":
            return {
                "status": "failed",
                "log_message": gemini_output["log_message"],
                "error_type": gemini_output["error_type"],
                "stack_trace": gemini_output["stack_trace"],
                "firestore_id": firestore_id,
            }

        output = gemini_output["gemini_output"]["output"]

        if "customer_notes_flag" in output.keys():
            output["customer_notes_flag"] = (
                True if len(output["customer_notes_flag"]) > 0 else False
            )
        else:
            continue  # Gemini input is in the wrong format so we skip it

        extracted_data["extraction"]["document_entities"] = (
            docai_client.update_and_append_to_doc_obj(
                project_id=settings.PROJECT_ID,
                new_field_values=output,
                doc_obj=extracted_data["extraction"]["document_entities"],
            )
        )

    return extracted_data


def process_child_documents(bucket: str, child_doc_list: list, json_gcs_uri: str, firestore_id: str):
    """
    This function processes the child documents extracted from the parent document.
    It will call the text extraction and Gemini endpoint for each child document.

    Arguments:
        project_id (str): GCP project ID.
        child_doc_list (list): List of child documents extracted from the parent document.
            * Expected form of the indexes
                {
                    'split': dict
                    'firestore_id': str
                    'duplicate': bool
                    'pdf_gcs_uri': str
                }
    """
    log_default(
        log_message="Kicking off Child Document Processing",
        json_payload=json.dumps({
            "firestore_id": firestore_id,
            "child_doc_list_length": len(child_doc_list),
        }),
    )

    docai_client = DocAIMetadataClient(project_id=settings.DOCAI_PROJECT_ID)
    gcs_dest_client = GCSFileManager(bucket=bucket)

    gemini_extraction_config = settings.GEMINI_EXTRACTION_CONFIGS

    # this will track the bucket and gcs path of the text extraction outputs
    new_child_doc_list = []

    po_count = 0

    for child_doc in child_doc_list:

        child_doc_dict = child_doc.model_dump()

        # Get child metadata vars
        child_firestore_id = child_doc_dict["firestore_id"]
        pdf_gcs_uri = child_doc_dict["pdf_gcs_uri"]

        # Log the document type and current state before filtering
        log_default(
            log_message="Processing child document",
            json_payload=json.dumps({
                "child_firestore_id": child_firestore_id,
                "document_type": child_doc_dict["split"]["type"],
                "po_count": po_count,
                "allowed_types": settings.EXTRACTION_DOCUMENT_TYPES,
                "will_process": (
                    child_doc_dict["split"]["type"] in settings.EXTRACTION_DOCUMENT_TYPES
                )
            }),
        )

        child_folder = get_path_and_file_name(parse_gcs_uri(pdf_gcs_uri)[1])[0]

        # Checking that the child document is the correct document type for extraction
        if child_doc_dict["split"]["type"] in settings.EXTRACTION_DOCUMENT_TYPES:
            # Check for filetype.json to determine which processor to use
            filetype_json_path = f"{child_folder}/filetype.json" if child_folder else "filetype.json"
            processor_id = settings.EXTRACTOR_PROCESSOR_ID
            processor_version_id = settings.EXTRACTOR_PROCESSOR_VERSION_ID
            
            try:
                # Try to read filetype.json to determine processor
                filetype_data = gcs_dest_client.download_file(filetype_json_path, "json")
                if filetype_data and filetype_data.get("file_type") == "excel_processed":
                    processor_id = settings.EXCEL_EXTRACTOR_PROCESSOR_ID
                    processor_version_id = settings.EXCEL_EXTRACTOR_PROCESSOR_VERSION_ID
                    log_default(
                        log_message="Excel processor selected for Excel-converted document",
                        json_payload=json.dumps({
                            "child_firestore_id": child_firestore_id,
                            "processor_id": processor_id,
                            "processor_version_id": processor_version_id,
                            "file_type": "excel_processed",
                            "processor_type": "excel_extractor"
                        }),
                    )
                else:
                    log_default(
                        log_message="Standard processor selected for PDF/Image document",
                        json_payload=json.dumps({
                            "child_firestore_id": child_firestore_id,
                            "processor_id": processor_id,
                            "processor_version_id": processor_version_id,
                            "file_type": "pdf_image",
                            "processor_type": "standard_extractor"
                        }),
                    )
            except Exception as e:
                # If filetype.json doesn't exist or can't be read, use regular processor
                log_default(
                    log_message="filetype.json not found, using standard processor",
                    json_payload=json.dumps({
                        "child_firestore_id": child_firestore_id,
                        "processor_id": processor_id,
                        "processor_version_id": processor_version_id,
                        "error": str(e),
                        "filetype_json_path": filetype_json_path,
                        "processor_type": "standard_extractor_fallback"
                    }),
                )
            
            # Define a sample request payload
            request_payload = {
                "gcs_uri": pdf_gcs_uri,
                "project_id": settings.DOCAI_PROJECT_ID,
                "processor_model_id": processor_id,
                "processor_model_version_id": processor_version_id,
                "batch": False,
            }
            
            # Log the final processor selection
            log_default(
                log_message="Starting text extraction with processor",
                json_payload=json.dumps({
                    "child_firestore_id": child_firestore_id,
                    "processor_id": processor_id,
                    "processor_version_id": processor_version_id,
                    "pdf_gcs_uri": pdf_gcs_uri
                }),
            )

            # Create DocAITextExtractionRequest object from test data
            request_object = DocAITextExtractionRequest(**request_payload)

            extracted_data = {}
            text_extraction_response = _perform_text_extraction(request_object)

            text_extraction_response_dict = text_extraction_response.model_dump()

            assert len(text_extraction_response_dict["documents"]) == 1

            document_dict = text_extraction_response_dict["documents"][0]["docai"]

            extracted_data["extraction"] = text_extraction_response_dict["documents"][
                0
            ]["extraction"]

            # Log extracted data
            log_default(
                log_message="Extracted Data from text_extraction step",
                json_payload=json.dumps(extracted_data),
            )

            # Check if the extracted data is empty
            if len(extracted_data["extraction"]["document_entities"]) == 0:
                # Create a dummy docai object
                document_dict = {
                    "entities": [],
                    "text": ""
                }

                # Upload DocAI to GCS
                docai_file_path = f"{child_folder}/docai.json"
                gcs_dest_client.upload_data(
                    file_path=docai_file_path, data=document_dict, return_uri=False
                )

                new_child_doc_list.append(
                    {
                        "bucket": bucket,  # this is the bucket the gcs_dest_client was initialized with
                        "doc_obj_path": docai_file_path,
                        "parsed_output_path": "None",
                        "pdf_gcs_uri": pdf_gcs_uri,
                        "docai": document_dict,
                        "firestore_id": child_firestore_id,
                        "split": child_doc_dict["split"],
                        "duplicate": child_doc_dict["duplicate"],
                    }
                )

                log_default(
                    log_message="Child Document is empty, processing...",
                    json_payload=json.dumps({
                        "reason": "Document is empty",
                        "child_firestore_id": child_firestore_id,
                        "document_type": child_doc_dict["split"]["type"],
                        "po_count": po_count
                    }),
                )

            # If the extracted data is not empty, we can process it
            else:
                # Now hit the bloomreach route to get the bloomreach values for the lines table
                extracted_data = get_document_bloomreach_values(
                    document_obj=extracted_data, json_gcs_uri=json_gcs_uri, firestore_id=child_firestore_id
                )

                # Send request to Gemini Text Extraction endpoint to handle missing fields, normalized fields and addresses parsing fields.
                gemini_requests = create_gemini_extraction_requests(
                    gcs_uri=pdf_gcs_uri,
                    extracted_data=extracted_data,
                    gemini_extraction_config=gemini_extraction_config,
                )

                gemini_responses = multi_gemini_request_call(gemini_requests)

                # Update entities with Gemini response
                extracted_data = update_extracted_data_with_gemini_response(
                    extracted_data=extracted_data,
                    gemini_responses=gemini_responses,
                    docai_client=docai_client,
                    firestore_id=child_firestore_id,
                )
                
                # Upload DocAI to GCS
                docai_file_path = f"{child_folder}/docai.json"
                gcs_dest_client.upload_data(
                    file_path=docai_file_path, data=document_dict, return_uri=False
                )

                # Upload Parsing Results to GCS
                extractions_file_path = f"{child_folder}/extractions.json"
                gcs_uri = gcs_dest_client.upload_data(
                    file_path=extractions_file_path, data=extracted_data
                )

                new_child_doc_list.append(
                    {
                        "bucket": bucket,  # this is the bucket the gcs_dest_client was initialized with
                        "doc_obj_path": docai_file_path,
                        "parsed_output_path": extractions_file_path,
                        "pdf_gcs_uri": pdf_gcs_uri,
                        "docai": document_dict,
                        "firestore_id": child_firestore_id,
                        "split": child_doc_dict["split"],
                        "duplicate": child_doc_dict["duplicate"],
                    }
                )

            po_count += 1

        # If child document is type 'Other' we want to write it to GCS / BQ, but don't need to process it further.
        elif child_doc_dict["split"]["type"] == "Other":

                # Create a dummy docai object
                document_dict = {
                    "entities": [],
                    "text": ""
                }

                # Upload DocAI to GCS
                docai_file_path = f"{child_folder}/docai.json"
                gcs_dest_client.upload_data(
                    file_path=docai_file_path, data=document_dict, return_uri=False
                )

                new_child_doc_list.append(
                    {
                        "bucket": bucket,  # this is the bucket the gcs_dest_client was initialized with
                        "doc_obj_path": docai_file_path,
                        "parsed_output_path": "None",
                        "pdf_gcs_uri": pdf_gcs_uri,
                        "docai": document_dict,
                        "firestore_id": child_firestore_id,
                        "split": child_doc_dict["split"],
                        "duplicate": child_doc_dict["duplicate"],
                    }
                )

                log_default(
                    log_message="Child Document is type 'Other', processing...",
                    json_payload=json.dumps({
                        "reason": "Document type is 'Other'",
                        "child_firestore_id": child_firestore_id,
                        "document_type": child_doc_dict["split"]["type"],
                        "po_count": po_count
                    }),
                )

    # Log final state
    log_default(
        log_message="Completed processing child documents",
        json_payload=json.dumps({
            "firestore_id": firestore_id,
            "initial_child_doc_count": len(child_doc_list),
            "final_child_doc_count": len(new_child_doc_list),
            "po_count": po_count
        }),
    )

    return new_child_doc_list


def send_child_documents_to_gcs_and_update_firestore(
    processed_child_docs: List[Dict[str, Any]],
    parent_firestore_id: str,
):
    """
    Args:
        processed_child_docs (List[Dict[str, Any]]): List of child documents to send to GCS and update Firestore.
        parent_firestore_id (str): The Firestore ID of the parent document.

    Returns:
        None
    """

    gcs_handoff_client = GCSFileManager(bucket=settings.GCS_HANDOFF_BUCKET)
    firestore_client = FirestoreClass(
        database=settings.FIRESTORE_DATABASE, project_id=settings.PROJECT_ID
    )

    # Update

    for child_doc in processed_child_docs:

        destination_folder, exception_reason = (
            get_destination_folder_and_exception_type(
                document_type=child_doc["split"]["type"],
                child_doc=child_doc,
            )
        )

        firestore_client.update_document(
            settings.FIRESTORE_CHILD_COLLECTION,
            child_doc["firestore_id"],
            {"status": "Complete", "exception_type": exception_reason},
        )


@router.post(
    path="/text_extraction",
    status_code=status.HTTP_200_OK,
)
def workflow_text_extraction(text_extraction_request: TextExtractionRequest):

    try:
        # Parse request json to extract required fields
        firestore_id = text_extraction_request.parent_firestore_id
        parent_gcs_uri = text_extraction_request.parent_gcs_uri
        json_gcs_uri = text_extraction_request.json_gcs_uri
        children_uris = text_extraction_request.children

        bucket, _ = parse_gcs_uri(parent_gcs_uri)

        log_default(
            log_message="Text Extraction Triggered",
            json_payload=json.dumps({"firestore_id": firestore_id}),
        )

        # For testing purposes
        if "failure_text_extraction" in parent_gcs_uri:
            raise Exception("Test failure in text_extraction endpoint")

        # Step 1: Validate the splitter-processor status
        if text_extraction_request.status != "success":
            log_error(
                function_name="workflow_text_extraction",
                endpoint="text_extraction",
                log_message="Text extraction job failed or did not return a success state.",
                error_type="HTTPException",
                json_payload=json.dumps({"firestore_id": firestore_id}),
            )
            return {
                "status": "failed",
                "log_message": "text-extraction job failed",
                "error_type": "text-extraction job failed",
                "stack_trace": None,
                "firestore_id": firestore_id,
            }

        # Step 2: Process the child documents
        processed_child_docs = process_child_documents(
            bucket=bucket, child_doc_list=children_uris, json_gcs_uri=json_gcs_uri, firestore_id=firestore_id
        )

        log_default(
            log_message="Text Extraction Processed Children",
            json_payload=json.dumps({"firestore_id": firestore_id, "processed_child_docs": processed_child_docs}),
        )

        # Remove json objects from processed_child_docs
        for child_doc in processed_child_docs:
            child_doc.pop("docai")

        log_default(
            log_message="Text Extraction Processed Children (after removing docai)",
            json_payload=json.dumps({"firestore_id": firestore_id, "processed_child_docs": processed_child_docs}),
        )

        # Step 4: Construct the response payload (using original code)
        response_payload = TextExtractionResponse(
            status="success",
            parent_gcs_uri=parent_gcs_uri,
            firestore_id=firestore_id,
            children=processed_child_docs,
        )

        log_default(
            log_message="Text extraction successful",
            json_payload=response_payload.json(),
        )

        return response_payload

    except Exception as e:
        stack_trace = traceback.format_exc()
        log_error(
            function_name="workflow_text_extraction",
            endpoint="text_extraction",
            log_message=str(e),
            error_type=type(e).__name__,
            stack_trace=f"{firestore_id}: {stack_trace}",
        )
        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
            "firestore_id": firestore_id,
        }
