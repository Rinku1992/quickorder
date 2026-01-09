import json
import os
import sys

# Get the directory of the current script
current_dir = os.path.dirname(os.path.abspath(__file__))

# Move one level up to the parent directory
parent_dir = os.path.abspath(os.path.join(current_dir, os.pardir))

# Add the parent directory to sys.path
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from config import get_settings
from models import SplitDocumentRequest
from routes.split_document import split_document_route
from services import FirestoreClass, GCSFileManager
from utils import parse_gcs_uri

settings = get_settings()


def get_splitter_request_payload(
    gcs_uri,
    num_pages,
):

    # create dummy firestore record
    firestore = FirestoreClass(
        database=settings.FIRESTORE_DATABASE, project_id=settings.PROJECT_ID
    )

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
            "num_pages": num_pages,
        },
        add_create_date=True,
    )

    request_payload = {
        "firestore_id": firestore_id,
        "gcs_uri": gcs_uri,
        "num_pages": num_pages,
        "retry": False,
    }

    # Create DocAITextExtractionRequest object from test data
    request_object = SplitDocumentRequest(**request_payload)

    # Call _perform_text_extraction directly and pass the request object
    response = split_document_route(split_document_request=request_object)

    return response


def test_perform_splitter_success(
    gcs_uri="gs://st-fbm-us-ap-po-client-processing-dev/uncompressed/245010295-00/245010295-00.pdf",
):

    response = get_splitter_request_payload(gcs_uri=gcs_uri, num_pages=2)

    # # Check the response
    assert response.status == "success"
    assert response.children is not None, "Documents field should not be None"
    assert len(response.children) > 0, "Documents list should not be empty"

    print("\n")
    print("Test passed successfully: test_perform_splitter_success")
    print("\n")

    response_data = response.model_dump()
    # File path to save the JSON data
    output_file = "tests/response_objects/workflow_to_splitter_response.json"
    output_dir = os.path.dirname(output_file)

    # Create the directory if it doesn't exist
    if not os.path.exists(output_dir):
        print("Creating directory:", output_dir)
        os.makedirs(output_dir)

    # Write the data to the file
    with open(output_file, "w") as json_file:
        json.dump(response_data, json_file, indent=4)  # Use indent for pretty-printing

    print(f"JSON data written to {output_file}")

    return response_data


if __name__ == "__main__":
    test_perform_splitter_success()
    # test_perform_text_extraction_failure()
