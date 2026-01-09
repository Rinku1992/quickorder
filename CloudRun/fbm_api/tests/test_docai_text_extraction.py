import os
import sys

# Get the directory of the current script
current_dir = os.path.dirname(os.path.abspath(__file__))

# Move one level up to the parent directory
parent_dir = os.path.abspath(os.path.join(current_dir, os.pardir))

# Add the parent directory to sys.path
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from models import DocAITextExtractionRequest
from routes.docai_text_extraction import _perform_text_extraction


def test_perform_text_extraction_success():
    # Define a sample request payload
    request_payload = {
        "gcs_uri": "gs://doc66/ip_testing/source_documents/invoices/invoice-template-us-neat-750px.pdf",
        "project_id": "ai-ml-team-sandbox",
        "processor_model_id": "ed97ee444d2aa822",
        "processor_model_version_id": "pretrained-invoice-v2.0-2023-12-06",
        # "normalized_fields": ["field1", "field2"],
        "batch": False,
    }

    # Create DocAITextExtractionRequest object from test data
    request_object = DocAITextExtractionRequest(**request_payload)

    # Call _perform_text_extraction directly and pass the request object
    response = _perform_text_extraction(request_object)

    print("\n\n")
    print(response.model_dump()["documents"][0].keys())

    # # Check the response
    assert response.status == "success"
    assert response.documents is not None, "Documents field should not be None"
    assert len(response.documents) > 0, "Documents list should not be empty"

    print("\n\n")
    print("Test passed successfully: test_perform_text_extraction_success")
    print("\n\n")
    return response


def test_perform_text_extraction_failure():
    # Define an invalid request payload to trigger an error
    request_payload = {
        "gcs_uri": "gs://doc66/ip_testing/source_documents/invoices",  # Intentionally setting to None
        "project_id": "ai-ml-team-sandbox",
        "processor_model_id": "ed97ee444d2aa822",
        "processor_model_version_id": "pretrained-invoice-v2.0-2023-12-06",
        # "normalized_fields": ["field1", "field2"],
        "batch": False,
    }

    # Create DocAITextExtractionRequest object from test data
    request_object = DocAITextExtractionRequest(**request_payload)

    # Call _perform_text_extraction directly and pass the request object
    response = _perform_text_extraction(request_object)

    # Check the response
    assert response["status"] == "failed"
    assert "log_message" in list(response.keys())
    assert "error_type" in list(response.keys())
    assert "stack_trace" in list(response.keys())

    print("\n\n")
    print("Test passed successfully: test_perform_text_extraction_failure")
    print("\n\n")


if __name__ == "__main__":
    test_perform_text_extraction_success()
    # test_perform_text_extraction_failure()
