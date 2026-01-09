import json
import traceback
from datetime import datetime, timezone
import uuid

from config import get_settings
from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from logging_config import log_default, log_error
from models import (
    SendEmailRequest,
    WorkflowFailureRequest,
    WorkflowFailureResponse,
    transform_header_data,
)
from routes.send_email import send_order_route
from services import BigQueryManager, FirestoreClass, GCSFileManager
from simple_alert import send_simple_alert
from utils import extract_file_path, get_base_file_name, parse_gcs_uri

settings = get_settings()
router = APIRouter()


@router.post(
    path="/workflow_failure",
    status_code=status.HTTP_200_OK,
    response_model=WorkflowFailureResponse,
)
def handle_workflow_failure(workflow_failure_request: WorkflowFailureRequest):

    # Parse request json to extract required fields
    firestore_id = workflow_failure_request.firestore_id
    gcs_uri = workflow_failure_request.gcs_uri
    json_gcs_uri = workflow_failure_request.json_gcs_uri
    num_pages = workflow_failure_request.num_pages
    retry = workflow_failure_request.retry
    failure_point = workflow_failure_request.failure_point
    error = workflow_failure_request.error
    error_type = error.get("error_type", "")
    stack_trace = error.get("stack_trace", "")
    log_message = error.get("log_message", "")

    try:

        log_error(
            function_name="handle_workflow_failure",
            endpoint="workflow_failure",
            log_message="Workflow Failure endpoint triggered",
            error_type=log_message,
            stack_trace=stack_trace,
            json_payload=json.dumps(
                {"firestore_id": firestore_id, "failure_point": failure_point}
            ),
        )

        # Send simple alert about the PO failure
        send_simple_alert(firestore_id, error, failure_point)

        # Initialize service clients
        gcs_client = GCSFileManager(bucket=settings.GCS_HANDOFF_BUCKET)

        firestore_client = FirestoreClass(
            database=settings.FIRESTORE_DATABASE,
            project_id=settings.PROJECT_ID,
        )

        big_query_client = BigQueryManager(dataset_id=settings.BIGQUERY_DATASET)

        # Write failure record to Big Query
        big_query_object = {
            "parent_firestore_id": firestore_id,
            "parent_gcs_uri": gcs_uri,
            "exception_type": log_message,
            "num_pages": num_pages,
            "retry": retry,
            "upload_timestamp": datetime.now(timezone.utc).isoformat(),
        }
        # Insert the record into the parent metadata table
        big_query_client.insert_rows(settings.PARENT_METADATA_TABLE, [big_query_object])

        if json_gcs_uri is not None:

            # If the json_gcs_uri is provided, download the header json and insert it into the header table
            gcs_processing_client = GCSFileManager(
                bucket=parse_gcs_uri(json_gcs_uri)[0]
            )
            header_json = gcs_processing_client.download_file(
                extract_file_path(json_gcs_uri), "json"
            )
            if header_json:
                header_data = transform_header_data(header_json)
                # Generate a unique child_firestore_id
                child_firestore_id = "NULL" + str(uuid.uuid4())
                header_data["child_firestore_id"] = child_firestore_id
                header_data["customer_notes"] = False
                # Insert the header data into the header table
                big_query_client.insert_rows(settings.HEADER_TABLE, [header_data])

                child_metadata_object = {
                    "parent_firestore_id": firestore_id,
                    "child_firestore_id": child_firestore_id,
                    "child_gcs_uri": "N/A",
                    "document_type": "N/A",
                    "document_type_confidence": -1,
                    "page_start": -1,
                    "page_end": -1,
                    "exception_type": log_message,
                }
                # Insert the record into the child metadata table
                big_query_client.insert_rows(
                    settings.CHILD_METADATA_TABLE, [child_metadata_object]
                )

        # Update firestore record to reflect failure
        firestore_client.update_document(
            settings.FIRESTORE_PARENT_COLLECTION,
            firestore_id,
            {
                "status": "Failed",
                "exception_type": "pipeline_failure",
                "failure_step": failure_point,
            },
        )

        # Move parent document to exceptions folder
        gcs_client.copy_file(
            source_gcs_uri=gcs_uri,
            destination_bucket_name=settings.GCS_HANDOFF_BUCKET,
            destination_folder_name=settings.HANDOFF_EXCEPTIONS_FOLDER,
        )

        # Step 4: Construct the response payload (using original code)
        response_payload = WorkflowFailureResponse(
            status="failure",
            firestore_id=firestore_id,
            parent_pdf_metadata_insert=big_query_object,
        )

        # Step 5: Construct send_email request object and call it
        send_email_request = SendEmailRequest(
            status="failure",
            firestore_id=firestore_id,
            header_json_gcs_uri=json_gcs_uri,
        )

        send_order_route(send_email_request)

        # Step 6: Log workflow failure endpoint result
        log_default(
            log_message="Workflow Failure endpoint successful",
            json_payload=response_payload.json(),
        )

        return response_payload

    except Exception as e:
        stack_trace = traceback.format_exc()
        log_error(
            function_name="handle_workflow_failure",
            endpoint="workflow_failure",
            log_message=str(e),
            error_type=type(e).__name__,
            stack_trace=f"{firestore_id}: {stack_trace}",
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal Server Error",
                "detail": "An unexpected error occurred",
            },
        )
