import json
import os
import smtplib
import sys
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from google.cloud import storage

# Get the directory of the current script
current_dir = os.path.dirname(os.path.abspath(__file__))

# Move one level up to the parent directory
parent_dir = os.path.abspath(os.path.join(current_dir, os.pardir))

# Add the parent directory to sys.path
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from models import BloomreachRequest
from routes.bloomreach import _bloomreach_route


def get_dummy_header_json():
    return {
        "placed_By_Customer_Email": "testuser@example.com",
        "requested_Delivery_Date": "08-23-2024",
        "customer_Number": "60261432",
        "order_Header_Notes": "Urgent delivery required.",
        "ship_To_Address": "123 Test Street, Test City, TX, 12345",
        "branch_Name": "Test Branch",
        "placed_By_Customer_Name": "John Doe",
        "placed_By_ASM_User_Email": "asm@example.com",
        "ship_To_Number": "206483",
        "ship_Via": "OT",
        "job_Site_Contact_Name": "Jane Doe",
        "inside_Sales_Rep": "salesrep@example.com",
        "customer_PO": "123456",
        "branch_Address": "456 Business Rd, Test City, TX, 12345",
        "outside_Sales_Rep": "",
        "job_Site_Contact_Phone": "123-456-7890",
        "requested_Delivery_Time": "Early AM",
        "myFBM_Number": "245010295-00",
        "customer_Name": "Test Company",
        "branch_Number": "245",
    }


def upload_to_gcs(bucket_name, folder_name, file_name, data):
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(f"{folder_name}/{file_name}")

    if blob.exists():
        print(
            f"File {file_name} already exists in GCS bucket {bucket_name}/{folder_name}. Using the existing file."
        )
    else:
        blob.upload_from_string(json.dumps(data), content_type="application/json")
        print(
            f"File {file_name} created and uploaded to GCS bucket {bucket_name}/{folder_name}."
        )

    return f"gs://{bucket_name}/{folder_name}/{file_name}"


def get_test_header_json_uri():
    bucket_name = "st-fbm-us-ap-po-client-intake-dev"
    folder_name = "tests"
    file_name = "bloomreach_test_dummy_header.json"
    dummy_header_json = get_dummy_header_json()

    # Upload to GCS or use existing file
    file_uri = upload_to_gcs(bucket_name, folder_name, file_name, dummy_header_json)
    print(f"File URI: {file_uri}")
    return file_uri


def test_bloomreach_integration():
    file_uri = get_test_header_json_uri()
    params = {"header_json_gcs_uri": file_uri, "query": "dry"}
    bloomreach_request = BloomreachRequest(**params)
    bloomreach_response = _bloomreach_route(bloomreach_request)

    # Assert statements to check the BloomreachResponse
    assert bloomreach_response is not None, "Bloomreach response is None"
    assert bloomreach_response.skus, "No SKUs found in the response"
    assert len(bloomreach_response.skus) > 0, "SKUs list is empty"
    assert (
        bloomreach_response.status != "failed"
    ), "Bloomreach response status is 'failed'"

    print("All assertions passed.")

    print(bloomreach_response.model_dump())


if __name__ == "__main__":
    test_bloomreach_integration()
