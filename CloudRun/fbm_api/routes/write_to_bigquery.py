import json
import traceback

from config import get_settings
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse
from logging_config import log_default, log_error

# from models import WriteResultsRequest, WriteResultsResponse
from models import WriteToBigQueryRequest, WriteToBigQueryResponse
from services import FirestoreClass
from utils import write_results

settings = get_settings()
router = APIRouter()


@router.post(
    path="/write_to_bigquery",
    status_code=status.HTTP_200_OK,
)
def write_results_route(write_results_request: WriteToBigQueryRequest):
    # Get the request JSON payload
    status = write_results_request.status
    parent_firestore_id = write_results_request.parent_firestore_id
    parent_gcs_uri = write_results_request.parent_gcs_uri
    retry = write_results_request.retry
    is_duplicate = write_results_request.is_duplicate
    header_json_gcs_uri = write_results_request.header_json_gcs_uri
    workflow_to_splitter_response = write_results_request.workflow_to_splitter_response
    workflow_to_text_extraction_response = (
        write_results_request.workflow_to_text_extraction_response
    )

    try:

        # define firestore client class
        firestore_client = FirestoreClass(
            database=settings.FIRESTORE_DATABASE,
            project_id=settings.PROJECT_ID,
        )

        log_default(
            log_message="write_results Cloud Run Job Triggered.",
            json_payload=json.dumps({"firestore_id": parent_firestore_id}),
        )

        # For testing purposes
        if "failure_write_to_bigquery" in parent_gcs_uri:
            raise Exception("Test failure in write_to_bigquery endpoint")

        # Process and upload the documents
        write_results_response = write_results(
            parent_firestore_id=parent_firestore_id,
            parent_gcs_uri=parent_gcs_uri,
            text_extraction_response=workflow_to_text_extraction_response,
            splitter_response=workflow_to_splitter_response,
            header_json_gcs_uri=header_json_gcs_uri,
            retry=retry,
            is_duplicate=is_duplicate,
        )

        log_default(
            log_message="Write results response",
            json_payload=json.dumps(write_results_response),
        )

        response_payload = WriteToBigQueryResponse(**write_results_response)

        log_default(
            log_message="Finished writing to big query function call.",
            json_payload=json.dumps(response_payload.dict()),
        )

        return response_payload

    except Exception as e:

        stack_trace = traceback.format_exc()
        log_error(
            function_name="write_results_route",
            endpoint="write_to_bigquery",
            log_message=str(e),
            error_type=type(e).__name__,
            stack_trace=f"{parent_firestore_id}: {stack_trace}",
        )

        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
            "firestore_id": parent_firestore_id,
        }
