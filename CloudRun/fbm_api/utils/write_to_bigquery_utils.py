import json
import logging
from datetime import datetime, timezone
from typing import Union
import traceback

from config import get_settings
from services import GCSFileManager
from models import (
    transform_header_data,
    transform_line_data,
    SplitDocumentResponse,
    TextExtractionResponse,
)
from utils import extract_file_path, get_base_file_name, parse_gcs_uri

settings = get_settings()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# def process_document(doc, gcs_client, is_invoice=False):
def process_document_line_items(
    child: dict,
):
    """
    Process a single document, download necessary files and return document metadata.
    """
    try:

        from services import DocAIMetadataClient

        docai_metadata_client = DocAIMetadataClient(
            project_id=settings.DOCAI_PROJECT_ID
        )

        # Read in the JSON data from GCS
        gcs_client = GCSFileManager(bucket=child["bucket"])
        text_extraction = gcs_client.download_file(
            child["parsed_output_path"], file_format="json"
        )

        child_firestore_id = child["firestore_id"]

        # Common child structure
        child_transform = transform_line_data(text_extraction)

        for x in range(len(child_transform)):
            child_transform[x]["child_firestore_id"] = child_firestore_id

        return child_transform
    except Exception as e:
        logger.error(
            "Failed to process document %s: %s",
            child["firestore_id"],
            e,
            exc_info=True,
            stack_info=True,
        )
        stack_trace = traceback.format_exc()

        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
            "firestore_id": child["firestore_id"],
        }


def get_header_labels(child):

    header_notes_value = None

    if child['parsed_output_path'] != "None":
        # Read in the JSON data from GCS
        gcs_client = GCSFileManager(bucket=child["bucket"])
        child_document = gcs_client.download_file(
            child["parsed_output_path"], file_format="json"
        )

        if "extraction" in child_document and "document_entities" in child_document["extraction"]:
            for entity in child_document["extraction"]["document_entities"]:
                if entity["type_"].lower() == "customer_notes_flag":
                    header_notes_value = entity["content"]
              
    logging.info(f"header_notes_value: {header_notes_value}")

    return {
        "customer_notes": header_notes_value,
    }


def process_child_metadata_success(
    child_document: dict,
    parent_firestore_id: str,
):

    child = {
        "parent_firestore_id": parent_firestore_id,
        "child_firestore_id": child_document["firestore_id"],
        "child_gcs_uri": child_document["pdf_gcs_uri"],
        "document_type": child_document["split"]["type"],
        "document_type_confidence": child_document["split"]["confidence"],
        "page_start": child_document["split"]["start_page"],
        "page_end": child_document["split"]["end_page"],
        "exception_type": None,
    }

    return child


def update_firestore(
    firestore_client,
    firestore_id,
    exception_type,
    firestore_collection,
):
    """
    Overview:
        Update Firestore with status and exception type.
    """
    try:
        firestore_client.update_document(
            firestore_collection,
            firestore_id,
            {"status": "Complete", "exception_type": exception_type},
        )
    except Exception as e:
        stack_trace = traceback.format_exc()
        logger.error(
            f"Failed to copy file and update Firestore for document {firestore_id}: {e}",
            exc_info=True,
            stack_info=True,
        )
        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
            "firestore_id": firestore_id,
        }


def copy_file_and_update_firestore(
    gcs_client,
    firestore_client,
    doc_uri,
    firestore_id,
    destination_folder,
    exception_type,
):
    """
    Copy file to the appropriate folder in GCS and update Firestore with status and exception type.
    """
    try:
        gcs_client.copy_file(
            source_gcs_uri=doc_uri,
            destination_bucket_name=settings.GCS_HANDOFF_BUCKET,
            destination_folder_name=destination_folder,
        )
        firestore_client.update_document(
            settings.FIRESTORE_PARENT_COLLECTION,
            firestore_id,
            {"status": "Complete", "exception_type": exception_type},
        )
    except Exception as e:
        stack_trace = traceback.format_exc()
        logger.error(
            f"Failed to copy file and update Firestore for document {firestore_id}: {e}",
            exc_info=True,
            stack_info=True,
        )
        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
            "firestore_id": firestore_id,
        }


def get_destination_folder_and_exception_type(
    document_type,
    child_doc: dict = None,
):
    """
    Determine the destination folder and exception type based on document status.

    Args:
        document_type (str): Type of document (invoice, po, etc.)
        child_doc (dict): Extraction JSON data
                This should contain the following keys:
                    {"docai": {"document_entities": [{"text_type": '', "confidence": 0.0}]}}
    """

    # TODO: Need to review this with Peyton on how we want to handle multiple document types (not applicable to PO use case)
    if isinstance(document_type, list):
        document_type = str(document_type)

    if child_doc.get("duplicate", None):
        return settings.HANDOFF_DUPLICATES_FOLDER, "duplicate"
    if child_doc:
        return settings.HANDOFF_PROCESSED_FOLDER, None
    return settings.HANDOFF_EXCEPTIONS_FOLDER, f"not_{document_type}"


def write_results_to_child_metadata_table(splitter_response, big_query_client):

    splitter_parent_firestore_id = splitter_response["firestore_id"]

    # Write to the child_pdf_metadata table in BigQuery
    child_metadata = []

    for child in splitter_response["children"]:
        try:
            bigquery_object = process_child_metadata_success(
                child, splitter_parent_firestore_id
            )
            child_metadata.append(bigquery_object)

        except Exception as e:
            logger.error(
                f"Failed to process child document {child['firestore_id']}: {e}",
                exc_info=True,
                stack_info=True,
            )

            return {
                "status": "failed",
                "log_message": str(e),
                "error_type": type(e).__name__,
                "stack_trace": stack_trace,
                "firestore_id": child["firestore_id"],
            }

    try:
        print(f"Inserting objects into {settings.CHILD_METADATA_TABLE}")
        big_query_client.insert_rows(settings.CHILD_METADATA_TABLE, child_metadata)
        return len(child_metadata)
    except Exception as e:
        logger.error(
            f"BigQuery insert failed {child_metadata}: {e}",
            exc_info=True,
            stack_info=True,
        )
        stack_trace = traceback.format_exc()

        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
            "firestore_id": splitter_parent_firestore_id,
        }


def write_results_to_header_table(
    text_extraction_response, header_json_gcs_uri, big_query_client
):
    
    logging.info(f"header_json_gcs_uri: {header_json_gcs_uri}")

    logging.info(f"text_extraction_response children: {text_extraction_response['children']}")
    # Check if there are purchase orders identified before we attempt to write the data
    if len(text_extraction_response["children"]) == 0:
        logging.info(f"No purchase orders found so we wrote zero rows to header table")
        return 0  # No purchase orders found so we wrote zero rows to header table

    text_parent_firestore_id = text_extraction_response["firestore_id"]

    # Read in JSON data from GCS for header table
    gcs_processing_client = GCSFileManager(bucket=parse_gcs_uri(header_json_gcs_uri)[0])
    header_json = gcs_processing_client.download_file(
        extract_file_path(header_json_gcs_uri), "json"
    )

    logging.info(f"header_json object: {header_json}")

    base_header_data = transform_header_data(header_json)

    logging.info(f"base_header_data: {base_header_data}")

    header = []

    for child in text_extraction_response["children"]:
        logger.info(f"child for current iteration: {child}")

        # Create a new copy of header_data for each child
        header_data = base_header_data.copy()

        # Now we need to add the child_firestore_id to the header_data and any customer header notes
        header_data["child_firestore_id"] = child["firestore_id"]
        header_data["parent_firestore_id"] = text_parent_firestore_id 
        header_label_data = get_header_labels(child)
        if header_label_data != {}:
            header_data["customer_notes"] = header_label_data.get(
                "customer_notes", False
            )
        else:
            header_data["customer_notes"] = False

        logger.info(f"header_data for current iteration: {header_data}")

        header.append(header_data)

    try:
        logging.info(f"final header object: {header}")
        print(f"Inserting objects into {settings.HEADER_TABLE}")
        big_query_client.insert_rows(settings.HEADER_TABLE, header)
        return len(header)
    except Exception as e:
        logger.error(
            f"BigQuery insert failed {header}: {e}",
            exc_info=True,
            stack_info=True,
        )
        stack_trace = traceback.format_exc()

        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
            "firestore_id": text_parent_firestore_id,
        }

def validate_json_email_values(header_json):
    """
    Validate the email values in the header JSON data.
    """
    required_keys = [
        "customer_name",
        "myfbm_number",
        "inside_sales_rep",
        "outside_sales_rep",
        "branch_contacts",
    ]

    for key in required_keys:
        if key not in header_json:
            return False

    return True


def write_result_to_parent_pdf_metadata_table(
    parent_firestore_id,
    header_json_gcs_uri,
    parent_gcs_uri,
    splitter_response,
    retry,
    big_query_client,
    is_duplicate,
    firestore_client,
):
    # Initialize the exception type as empty string
    exception_type = ""

    # Check the header JSON data for required email values
    gcs_processing_client = GCSFileManager(bucket=parse_gcs_uri(header_json_gcs_uri)[0])
    header_json = gcs_processing_client.download_file(
        extract_file_path(header_json_gcs_uri), "json"
    )

    valid_json = validate_json_email_values(header_json)

    # Create exception type that considers duplicate and missing email values
    if not valid_json:
        exception_type += "JSON missing email values. "

    if is_duplicate:
        logging.info('Is Duplicate\n\n')
        logging.info('parent_firestore_id\n\n')
        logging.info(parent_firestore_id)
        # First get the checksum from the parent document
        parent_doc = firestore_client.get_document(
            parent_firestore_id,
            settings.FIRESTORE_PARENT_COLLECTION
        )

        logging.info(f"Parent Doc: {parent_doc}\n\n")
        if parent_doc:
            checksum = parent_doc.get('file_checksum', None)

            logging.info(f"Checksum: {checksum}\n\n")
            
            if checksum:
                # Query Firestore for documents with matching checksum
                duplicate_query = {
                    "file_checksum": [
                        {"operator": "==", "value": checksum},
                    ],
                    "status": [
                        {"operator": "in", "value": ["In Progress", "Complete"]},
                    ],
                }
                
                duplicate_docs = firestore_client.get_filtered_collection(
                    settings.FIRESTORE_PARENT_COLLECTION, 
                    duplicate_query
                )
                logging.info(f"Duplicate Docs: {duplicate_docs}\n\n\n")
                duplicate_ids = [doc['firestore_key'] for doc in duplicate_docs]
                if duplicate_ids:
                    exception_type += f"Duplicate of {','.join(duplicate_ids)}"
                    logging.info(f"Duplicate of {','.join(duplicate_ids)}")

    if exception_type == "":
        exception_type = None

    # Write to the parent_pdf_metadata table in BigQuery
    parent_metadata = [
        {
            "parent_firestore_id": parent_firestore_id,
            "parent_gcs_uri": parent_gcs_uri,
            "exception_type": exception_type,
            "num_pages": splitter_response.get("num_pages", -1),
            "retry": retry,
            "upload_timestamp": datetime.now(timezone.utc).isoformat(),
        }
    ]

    try:
        print(f"Inserting objects to the {settings.PARENT_METADATA_TABLE}")
        big_query_client.insert_rows(settings.PARENT_METADATA_TABLE, parent_metadata)

        return len(parent_metadata)
    except Exception as e:
        logger.error(
            f"BigQuery insert failed {parent_metadata}: {e}",
            exc_info=True,
            stack_info=True,
        )
        stack_trace = traceback.format_exc()

        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
            "firestore_id": parent_firestore_id,
        }


def write_results_to_lines_table(text_extraction_response, big_query_client):

    logger.info(f"text_extraction_response: {text_extraction_response}")
    
    # Only process text extractions if the parsed_output_path is not None
    text_extraction_response['children'] = [child for child in text_extraction_response["children"] if child["parsed_output_path"] != "None"]

    # Check if there are purchase orders identified before we attempt to write the data
    if len(text_extraction_response["children"]) == 0:
        return 0  # No purchase orders found so we wrote zero lines

    logger.info(f"text_extraction_response: {text_extraction_response}")

    text_parent_firestore_id = text_extraction_response["firestore_id"]
    all_line_items = []
    # Loop through text_extraction_response object and process each child document for header and lines table
    for child_document in text_extraction_response["children"]:
        try:
            # Format child document entities for lines table in BigQuery
            line_items = process_document_line_items(child_document)
            # Add parent and child Firestore IDs to each line
            for line in line_items:
                line["parent_firestore_id"] = text_parent_firestore_id
                line["child_firestore_id"] = child_document["firestore_id"]
            all_line_items.extend(line_items)
        except Exception as e:
            logger.error(
                f"Failed to process child document {child_document['firestore_id']}: {e}",
                exc_info=True,
                stack_info=True,
            )
            stack_trace = traceback.format_exc()
            return {
                "status": "failed",
                "log_message": str(e),
                "error_type": type(e).__name__,
                "stack_trace": stack_trace,
                "firestore_id": child_document["firestore_id"],
            }

    # filter out lines with customer_Quantity == 0 or None, but keep at least one line ---
    original_count = len(all_line_items)
    filtered_line_items = [
        line for line in all_line_items
        if line.get("customer_Quantity") not in (0, None)
    ]
    # If all lines were filtered out, keep the first line
    if len(filtered_line_items) == 0:
        filtered_line_items = [all_line_items[0]]
        logger.info(f"All lines were filtered out, keeping the first line for posterity: {filtered_line_items}")
    filtered_count = len(filtered_line_items)
    logger.info(
        f"Filtered 0-value lines from lines table: original={original_count}, filtered={filtered_count}, parent_firestore_id={text_parent_firestore_id}"
    )

    #Assign unique line_id across all lines for this parent
    for idx, line in enumerate(filtered_line_items):
        line["line_id"] = idx

    try:
        if len(filtered_line_items) > 0:
            print(f"Inserting objects into {settings.LINES_TABLE}")
            big_query_client.insert_rows(settings.LINES_TABLE, filtered_line_items)

        return len(filtered_line_items)
    except Exception as e:
        logger.error(
            f"BigQuery insert failed {filtered_line_items}. Child GCS URI: {child_document['parsed_output_path']}: {e}",
            exc_info=True,
            stack_info=True,
        )
        stack_trace = traceback.format_exc()

        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
            "firestore_id": text_parent_firestore_id,
        }


def write_results(
    parent_firestore_id: str,
    parent_gcs_uri: str,
    text_extraction_response: dict,
    splitter_response: dict,
    header_json_gcs_uri: str,
    retry: bool,
    is_duplicate: bool,
):
    from services import BigQueryManager, FirestoreClass, GCSFileManager

    try:
        # Add debug logging
        logger.info(f"text_extraction_response type: {type(text_extraction_response)}")
        logger.info(f"splitter_response type: {type(splitter_response)}")
        logger.info(f"text_extraction_response: {text_extraction_response}")
        logger.info(f"splitter_response: {splitter_response}")

        gcs_handoff_client = GCSFileManager(bucket=settings.GCS_HANDOFF_BUCKET)
        gcs_processing_client = GCSFileManager(bucket=settings.GCS_PROCESSING_BUCKET)
        firestore_client = FirestoreClass(
            database=settings.FIRESTORE_DATABASE, project_id=settings.PROJECT_ID
        )
        big_query_client = BigQueryManager(dataset_id=settings.BIGQUERY_DATASET)

        # First define the destination folder based on whether the document is a duplicate or not.
        destination_folder = (
            settings.HANDOFF_DUPLICATES_FOLDER
            if is_duplicate
            else settings.HANDOFF_PROCESSED_FOLDER
        )

        # Define the handoff GCS URI for parent pdf metadata table
        handoff_gcs_uri = (
            "gs://"
            + settings.GCS_HANDOFF_BUCKET
            + "/"
            + destination_folder
            + "/"
            + get_base_file_name(parent_gcs_uri)
        )

        # Write to the parent_pdf_metadata table in BigQuery
        parent_pdf_metadata_write_result = write_result_to_parent_pdf_metadata_table(
            parent_firestore_id,
            header_json_gcs_uri,
            handoff_gcs_uri,
            splitter_response,
            retry,
            big_query_client,
            is_duplicate,
            firestore_client
        )

        # Write to the child_pdf_metadata table in BigQuery
        child_pdf_metadata_write_result = write_results_to_child_metadata_table(
            splitter_response=splitter_response, big_query_client=big_query_client
        )

        # Write to the header table in BigQuery
        header_write_result = write_results_to_header_table(
            text_extraction_response, header_json_gcs_uri, big_query_client)

        # Write to the lines table in BigQuery
        lines_write_result = write_results_to_lines_table(
            text_extraction_response, big_query_client
        )

        # This will confirm that all BigQuery writes/inserts were successful
        if (
            type(parent_pdf_metadata_write_result) == int
            and type(child_pdf_metadata_write_result) == int
            and type(header_write_result) == int
            and type(lines_write_result) == int
        ):

            # Update child Firestore documents status
            for child_document in splitter_response["children"]:
                try:
                    # Get the destination folder and exception type
                    _, exception_type = get_destination_folder_and_exception_type(
                        child_document["split"]["type"], child_document
                    )

                    firestore_client.update_document(
                        settings.FIRESTORE_CHILD_COLLECTION,
                        child_document["firestore_id"],
                        {"status": "Complete", "exception_type": exception_type},
                    )

                except Exception as e:
                    logger.error(
                        f"Failed to handle document {text_extraction_response["parent_gcs_uri"]}: {e}",
                        exc_info=True,
                        stack_info=True,
                    )
                    return {
                        "status": "failed",
                        "log_message": str(e),
                        "error_type": type(e).__name__,
                        "stack_trace": stack_trace,
                        "firestore_id": text_extraction_response["firestore_id"],
                    }

        else:
            raise Exception(
                "Failed to write to BigQuery, skipping GCS and Firestore writes."
            )

        # Update parent Firestore document status and send source document to processed folder
        try:

            destination_folder = (
                settings.HANDOFF_DUPLICATES_FOLDER
                if is_duplicate
                else settings.HANDOFF_PROCESSED_FOLDER
            )

            copy_file_and_update_firestore(
                gcs_client=gcs_handoff_client,
                firestore_client=firestore_client,
                doc_uri=text_extraction_response["parent_gcs_uri"],
                firestore_id=text_extraction_response["firestore_id"],
                destination_folder=destination_folder,
                exception_type=None,
            )

        except Exception as e:
            logger.error(f"Failed to update parent Firestore document: {e}")
            stack_trace = traceback.format_exc()

            return {
                "status": "failed",
                "log_message": str(e),
                "error_type": type(e).__name__,
                "stack_trace": stack_trace,
                "firestore_id": parent_firestore_id,
            }

        return {
            "status": "success",
            "firestore_id": parent_firestore_id,
            "lines": lines_write_result,
            "header": header_write_result,
            "parent_pdf_metadata": parent_pdf_metadata_write_result,
            "child_pdf_metadata": child_pdf_metadata_write_result,
        }

    except Exception as e:
        logger.error(f"Failed to write results: {e}")
        stack_trace = traceback.format_exc()

        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
            "firestore_id": parent_firestore_id,
        }
