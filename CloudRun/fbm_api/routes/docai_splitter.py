import json
import traceback

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse
from logging_config import log_default, log_error
from models import (
    DocAISplitterChildDocument,
    DocAISplitterRequest,
    DocAISplitterResponse,
    DocumentInfo,
    SplitDetails,
)
from utils import (
    extract_splits_from_documents,
    get_document_splits,
    get_path_and_file_name,
    parse_gcs_uri,
)

router = APIRouter()


def _perform_split_document(
    docai_splitter_request: DocAISplitterRequest, test_document_dict_list: list = None
):
    """
    Overview:
        Performs the document splitting operation based on the input request.
        This function either uses real document processing or simulated data for testing.
        It extracts child document splits and constructs a response object.

    Arguments:
        docai_splitter_request (DocAISplitterRequest): The request object containing GCS URI, project details,
                                                      processor model information, and other parameters.
        test_document_dict_list (list, optional): A list of test document dictionaries simulating AI model responses.
                                                  Defaults to None.

    Returns:
        DocAISplitterResponse: If successful, returns a response object containing document split details.
        dict: If an error occurs, returns a dictionary with error status, message, type, and stack trace.
    """

    gcs_uri = docai_splitter_request.gcs_uri
    project_id = docai_splitter_request.project_id
    model_id = docai_splitter_request.processor_model_id
    model_version_id = docai_splitter_request.processor_model_version_id
    normalized_fields = docai_splitter_request.normalized_fields
    batch_processing = docai_splitter_request.batch

    try:
        _, file_path = parse_gcs_uri(gcs_uri)
        _, file_name = get_path_and_file_name(file_path)

        # START: Code for testing workflow failure handling
        is_failure_file = file_name == "failure_test.pdf"

        if is_failure_file:
            raise Exception("Failure file detected")
        # END: code for testing workflow failure handling

        if test_document_dict_list:
            # Use test json data to simulate the response from the AI model
            document_dict_list = test_document_dict_list
        else:
            # make prediction
            document_dict_list = extract_splits_from_documents(
                pdf_uri=gcs_uri,
                project_id=project_id,
                processor_model_id=model_id,
                processor_version_id=model_version_id,
                normalized_fields=normalized_fields,
                batch=batch_processing,
            )

        # Create reponse object to return
        document_info_list = []

        for doc in document_dict_list:
            document_dict = doc["document_dict"]
            doc_uri = doc["pdf_uri"]

            # Get prediction splits (children) for the document
            children_splits = get_document_splits(
                document_dict
            )  # Returns a list of split dictionaries

            # Construct ChildDocument objects for each child split
            children = [
                DocAISplitterChildDocument(
                    split=SplitDetails(
                        type=child_split["type"],
                        start_page=child_split["start_page"],
                        end_page=child_split["end_page"],
                        confidence=child_split["confidence"],
                    ),
                    # document_classification=child_split["document_classification"] # TODO: Don't have a value for this currently, need to better understand what this represents
                )
                for child_split in children_splits
            ]

            # Create a DocumentInfo object for this document
            document_info = DocumentInfo(
                gcs_uri=doc_uri, document_dict=document_dict, children=children
            )

            # Add to the document info list
            document_info_list.append(document_info)

        # Create the final response object
        response_object = DocAISplitterResponse(
            status="success", documents=document_info_list
        )

        return response_object

    except Exception as e:
        stack_trace = traceback.format_exc()
        log_error(
            function_name="_perform_split_document",
            endpoint="docai_splitter",
            log_message=str(e),
            error_type=type(e).__name__,
            stack_trace=stack_trace,
        )
        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
        }


@router.post(
    path="/docai_splitter",
    status_code=status.HTTP_200_OK,
)
def split_document_route(docai_splitter_request: DocAISplitterRequest):
    """
    Overview:
        Handles the HTTP POST request to split a document using the DocAI Splitter.
        It delegates the actual processing to the `_perform_split_document` function.

    Arguments:
        docai_splitter_request (DocAISplitterRequest): The request object containing input parameters
                                                      such as GCS URI, project ID, processor model ID,
                                                      and normalized fields.

    Returns:
        JSONResponse: A JSON response containing the document split results or error details.
    """
    response = _perform_split_document(docai_splitter_request)
    return response
