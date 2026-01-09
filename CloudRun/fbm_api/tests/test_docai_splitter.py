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

from models import DocAISplitterRequest
from routes.docai_splitter import _perform_split_document
from services import GCSFileManager


def test_perform_splitter_success():
    # Define a sample request payload
    request_payload = {
        "gcs_uri": "gs://doc66/dummy_folder/dummy_pdf_file.pdf",
        "project_id": "ai-ml-team-sandbox",
        "processor_model_id": "ed97ee444d2aa822",  # currently using the same extractor model as we need a valid extractor to initalize the docai client
        "processor_model_version_id": "pretrained-invoice-v2.0-2023-12-06",
        # "normalized_fields": ["field1", "field2"],
        "batch": False,
    }

    # Create DocAITextExtractionRequest object from test data
    request_object = DocAISplitterRequest(**request_payload)

    # Load in JSON object as sample data to test the formation of the response object
    sample_data_dir = os.path.join(current_dir, "sample_data")

    # JSON file paths
    file1_path = os.path.join(sample_data_dir, "1-page-splitter-test.json")
    file2_path = os.path.join(sample_data_dir, "2-page-splitter-test.json")

    # Function to read a JSON file
    def read_json(file_path):
        with open(file_path, "r") as f:
            return json.load(f)

    # Read the JSON files
    data1 = read_json(file1_path)
    data2 = read_json(file2_path)

    document_object_list = [
        {
            "document_dict": data1,
            "pdf_uri": "gs://doc66/dummy_folder/dummy_pdf_file0.pdf",
        },
        {
            "document_dict": data2,
            "pdf_uri": "gs://doc66/dummy_folder/dummy_pdf_file1.pdf",
        },
    ]

    # Call _perform_text_extraction directly and pass the request object
    response = _perform_split_document(
        docai_splitter_request=request_object,
        test_document_dict_list=document_object_list,
    )

    print(f"Contains {len(response.documents)} document objects")

    print("\n")
    print("Printing the split details for each child document")
    for doc in response.documents:
        for child in doc.children:
            print(child.split)

    # # Check the response
    assert response.status == "success"
    assert response.documents is not None, "Documents field should not be None"
    assert len(response.documents) > 0, "Documents list should not be empty"

    print("\n")
    print("Test passed successfully: test_perform_text_extraction_success")
    print("\n")


# def test_perform_text_extraction_failure():
#     # Define an invalid request payload to trigger an error
#     request_payload = {
#         "gcs_uri": "gs://doc66/ip_testing/source_documents/invoices",  # Intentionally setting to None
#         "project_id": "ai-ml-team-sandbox",
#         "processor_model_id": "ed97ee444d2aa822",
#         "processor_model_version_id": "pretrained-invoice-v2.0-2023-12-06",
#         # "normalized_fields": ["field1", "field2"],
#         "batch": False,
#     }

#     # Create DocAITextExtractionRequest object from test data
#     request_object = DocAITextExtractionRequest(**request_payload)

#     # Call _perform_text_extraction directly and pass the request object
#     response = _perform_text_extraction(request_object)

#     # Check the response
#     assert response["status"] == "failed"
#     assert "log_message" in list(response.keys())
#     assert "error_type" in list(response.keys())
#     assert "stack_trace" in list(response.keys())

#     print("\n\n")
#     print("Test passed successfully: test_perform_text_extraction_failure")
#     print("\n\n")


if __name__ == "__main__":
    test_perform_splitter_success()
    # test_perform_text_extraction_failure()
