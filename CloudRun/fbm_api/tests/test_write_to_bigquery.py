import os
import sys
import json

# Get the directory of the current script
current_dir = os.path.dirname(os.path.abspath(__file__))

# Move one level up to the parent directory
parent_dir = os.path.abspath(os.path.join(current_dir, os.pardir))

# Add the parent directory to sys.path
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from config import get_settings

from utils import parse_gcs_uri

settings = get_settings()

# from routes.docai_text_extraction import _perform_text_extraction
# from routes.text_extraction import workflow_text_extraction
# from routes.split_document import _perform_split_document
# from tests.test_workflow_to_splitter import get_splitter_request_payload
from routes.write_to_bigquery import write_results_route
from models import WriteToBigQueryRequest, SplitDocumentResponse, TextExtractionResponse
from services import DocumentAIClient


def create_dummy_text_extraction_response(
    local_path="tests/response_objects/workflow_to_text_extraction_response_non_po.json",
):

    with open(local_path, "r") as file:
        text_extraction_response_json = json.load(file)

    text_extraction_response = TextExtractionResponse(**text_extraction_response_json)

    return text_extraction_response


def create_dummy_splitter_response():

    with open("tests/response_objects/workflow_to_splitter_response.json", "r") as file:
        splitter_response_json = json.load(file)

    splitter_response = SplitDocumentResponse(**splitter_response_json)

    return splitter_response


def create_dummy_firestore_records(splitter_response: SplitDocumentResponse):

    from services import FirestoreClass

    # create dummy firestore record
    firestore = FirestoreClass(
        database=settings.FIRESTORE_DATABASE, project_id=settings.PROJECT_ID
    )

    gcs_uri = splitter_response.parent_gcs_uri

    file_path, bucket = parse_gcs_uri(gcs_uri)

    firestore_id = firestore.create_document(
        collection="fbm_po_files",
        insert_dict={
            "bucket": bucket,
            "exception_type": None,
            "file_checksum": 12345676789,
            "file_name": file_path.split("/")[-1],
            "file_path": file_path,
            "json_gcs_uri": "",
            "gcs_uri": gcs_uri,
            "num_pages": splitter_response.num_pages,
        },
        add_create_date=True,
    )

    return firestore_id


def test_write_to_bigquery_success():

    # Start by making a dummy version of a workflow to text extraction response object
    text_extraction_response = create_dummy_text_extraction_response(
        local_path="tests/response_objects/workflow_to_text_extraction_response.json"
    )
    # Create dummy verison of workflow to splitter response object
    splitter_response = create_dummy_splitter_response()

    dummy_firestore_id = create_dummy_firestore_records(splitter_response)

    # update the parent_firestore_id in the response objects
    text_extraction_response.firestore_id = dummy_firestore_id
    splitter_response.firestore_id = dummy_firestore_id

    # Create a request object for the write_to_bigquery route
    request_obj = WriteToBigQueryRequest(
        status="success",
        parent_firestore_id=dummy_firestore_id,
        parent_gcs_uri=text_extraction_response.parent_gcs_uri,
        retry=False,
        is_duplicate=False,
        header_json_gcs_uri="gs://st-fbm-us-ap-po-client-processing-dev/sfcxaGYO4ZSFRfe0Fkkj/parent_document/FBM-03118005.json",
        workflow_to_splitter_response=splitter_response.model_dump(),
        workflow_to_text_extraction_response=text_extraction_response.model_dump(),
    )

    response = write_results_route(request_obj)

    print(response)

    print("\n\n")
    print(f"WriteToBigQueryResponse Keys: {response.model_dump().keys()}")

    assert response.status == "success"

    print("\n\n")
    print("Test passed successfully: test_write_to_bigquery_success")
    print("\n\n")

    return response


def test_write_to_bigquery_failure():
    # Start by making a dummy version of a workflow to text extraction response object
    text_extraction_response = create_dummy_text_extraction_response()
    # Create dummy verison of workflow to splitter response object
    splitter_response = create_dummy_splitter_response()

    dummy_firestore_id = create_dummy_firestore_records(splitter_response)

    # update the parent_firestore_id in the response objects
    text_extraction_response.firestore_id = dummy_firestore_id
    splitter_response.firestore_id = dummy_firestore_id

    # Create a request object for the write_to_bigquery route
    request_obj = WriteToBigQueryRequest(
        status="success",
        parent_firestore_id=dummy_firestore_id,
        parent_gcs_uri=text_extraction_response.parent_gcs_uri,
        retry=False,
        is_duplicate=True,
        header_json_gcs_uri="gs://st-fbm-us-ap-po-client-processing-dev/sfcxaGYO4ZSFRfe0Fkkj/parent_document/FBM-03118005.json",
        workflow_to_splitter_response=splitter_response.model_dump(),
        workflow_to_text_extraction_response=text_extraction_response.model_dump(),
    )

    response = write_results_route(request_obj)

    print(response)

    print("\n\n")
    print(f"WriteToBigQueryResponse Keys: {response.model_dump().keys()}")

    assert response.status == "success"

    print("\n\n")
    print("Test passed successfully: test_write_to_bigquery_success")
    print("\n\n")

    return response


if __name__ == "__main__":
    test_write_to_bigquery_success()
    # test_write_to_bigquery_failure()
