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

from models import DocAITextExtractionRequest, TextExtractionRequest
from routes.docai_text_extraction import _perform_text_extraction
from routes.text_extraction import workflow_text_extraction
from tests.test_workflow_to_splitter import test_perform_splitter_success


def test_workflow_to_text_extraction_success():
    # Define a sample request payload

    splitter_response_dict = test_perform_splitter_success()

    # Build text_extraction request
    text_extraction_request = TextExtractionRequest(
        status="success",
        parent_firestore_id=splitter_response_dict["firestore_id"],
        parent_gcs_uri=splitter_response_dict["parent_gcs_uri"],
        json_gcs_uri="gs://st-fbm-us-ap-po-client-intake-dev/tests/bloomreach_test_dummy_header.json",
        children=splitter_response_dict["children"],
    )

    # Call workflow_text_extraction directly and pass the text_extraction_request object
    response = workflow_text_extraction(text_extraction_request)

    print("\n\n")
    print(f"Workflow Text Extraction Response Keys: {response.model_dump().keys()}")

    # Check the response
    assert response.status == "success"
    assert response.children is not None, "Documents field should not be None"
    assert len(response.children) > 0, "Documents list should not be empty"

    print("\n\n")
    print("Test passed successfully: test_perform_text_extraction_success")
    print("\n\n")

    import json

    response_data = response.model_dump()
    # File path to save the JSON data
    output_file = "tests/response_objects/workflow_to_text_extraction_response.json"
    # Write the data to the file
    with open(output_file, "w") as json_file:
        json.dump(response_data, json_file, indent=4)  # Use indent for pretty-printing

    print(f"JSON data written to {output_file}")

    return response


def test_workflow_to_text_extraction_failure():
    # Define an invalid request payload to trigger an error

    non_po_uri = "gs://st-fbm-us-ap-po-client-processing-dev/sfcxaGYO4ZSFRfe0Fkkj/parent_document/FBM-03118005.pdf"

    splitter_response_dict = test_perform_splitter_success(gcs_uri=non_po_uri)

    # Build text_extraction request
    text_extraction_request = TextExtractionRequest(
        status="success",
        parent_firestore_id=splitter_response_dict["firestore_id"],
        parent_gcs_uri=splitter_response_dict["parent_gcs_uri"],
        json_gcs_uri="gs://st-fbm-us-ap-po-client-intake-dev/tests/bloomreach_test_dummy_header.json",
        children=splitter_response_dict["children"],
    )

    # Call workflow_text_extraction directly and pass the text_extraction_request object
    response = workflow_text_extraction(text_extraction_request)

    print("\n\n")
    print(f"Workflow Text Extraction Response Keys: {response.model_dump().keys()}")

    # Check the response
    assert len(response.children) == 0, "Documents list should be empty"

    print("\n\n")
    print("Test passed successfully: test_perform_text_extraction_failure")
    print("\n\n")

    import json

    response_data = response.model_dump()
    # File path to save the JSON data
    output_file = (
        "tests/response_objects/workflow_to_text_extraction_response_non_po.json"
    )
    # Write the data to the file
    with open(output_file, "w") as json_file:
        json.dump(response_data, json_file, indent=4)  # Use indent for pretty-printing

    print(f"JSON data written to {output_file}")

    return response


if __name__ == "__main__":
    test_workflow_to_text_extraction_success()
    # test_workflow_to_text_extraction_failure()
