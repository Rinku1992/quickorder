import base64
import json
import os
from datetime import datetime, timezone
import traceback
import functions_framework
from google.cloud import storage
from services import BigQueryManager, FirestoreClass, GCPCloudTaskClient, GCSFileManager
from utils import (
    calculate_checksum_from_bytes,
    get_number_of_pages,
    get_path_and_file_name,
    get_pdf_bytes_from_gcs,
    handle_exception,
    is_image_file,
    is_docx_file,
    convert_image_to_pdf,
    convert_docx_to_pdf,
    get_image_bytes_from_gcs,
    remove_file_extension,
    convert_excel_to_pdf_in_pipeline,
)

from VariableConfig import (
    BIGQUERY_DATASET,
    CLOUD_TASK_LOC,
    CLOUD_TASK_QUEUE,
    FIRESTORE_COLLECTION,
    FIRESTORE_DATABASE,
    PROCESSING_BUCKET,
    PROJECT_ID,
    WORKFLOW_INVOCATION_SA,
    WORKFLOW_INVOCATION_URL,
    BIGQUERY_TABLE,
)

# Initialize the clients
task_client = GCPCloudTaskClient(
    project=PROJECT_ID,
    location=CLOUD_TASK_LOC,
    queue=CLOUD_TASK_QUEUE,
    service_account_email=WORKFLOW_INVOCATION_SA,
)
fs_class = FirestoreClass(database=FIRESTORE_DATABASE, project_id=PROJECT_ID)
big_query_client = BigQueryManager(dataset_id=BIGQUERY_DATASET)

# local testing variable
is_local = True


@functions_framework.cloud_event
def ingest_document(cloud_event):
    """Triggered by a change to a Cloud Storage bucket."""

    cloud_event = cloud_event.data
    # Establish variables from the cloud event
    file_path = cloud_event["name"]
    path, base_file_name = get_path_and_file_name(file_path)
    duplicate_override = path == "retry"
    path = None if path == "" else path
    bucket_name = cloud_event["bucket"]
    create_time = cloud_event["timeCreated"]
    gcs_file_uri = f"gs://{bucket_name}/{file_path}"
    exception_folder = "exceptions"
    duplicate_folder = "duplicates"
    exception_type = None
    batch_document = False
    pdf_file_path = None
    pdf_gcs_uri = None
    json_gcs_uri = None
    checksum = None

    if "test_retry_functionality" in file_path:

        print("Test retry functionality")

        task_client = GCPCloudTaskClient(
            project=PROJECT_ID,
            location=CLOUD_TASK_LOC,
            queue=CLOUD_TASK_QUEUE,
            service_account_email=WORKFLOW_INVOCATION_SA,
            fail_once=True,
        )
    else:
        task_client = GCPCloudTaskClient(
            project=PROJECT_ID,
            location=CLOUD_TASK_LOC,
            queue=CLOUD_TASK_QUEUE,
            service_account_email=WORKFLOW_INVOCATION_SA,
        )

    # Initialize GCS client
    gcs_client = GCSFileManager(bucket=bucket_name)

    try:

        # For testing purposes
        if "failure_cloud_function" in file_path:
            raise Exception("Test failure in Cloud Function.")
        if "test_document_process" in file_path:
            duplicate_override = True

        # Step 1: Check file type and process accordingly
        if gcs_file_uri.lower().endswith(".zip"):
            print(f"File {gcs_file_uri} is a ZIP file.")

            # Step 2: Unzip the file
            unzipped_files = gcs_client.unzip_files(gcs_file_uri, PROCESSING_BUCKET)

            print(f"Unzipped files: {unzipped_files}")

            # Step 2: Calculate the checksum (SHA-256) from the byte string of the PDF/image
            # And let's get the zip files
            for file in unzipped_files:
                file_bucket_name = file.split("/")[2]

                # Handle PDF files
                if file.lower().endswith(".pdf"):
                    pdf_file_path = file.split(f"{file_bucket_name}/")[-1]
                    pdf_gcs_uri = file
                    pdf_base_file_name = pdf_file_path.split("/")[-1]
                    file_bytes = get_pdf_bytes_from_gcs(
                        file_bucket_name, file.split(f"{file_bucket_name}/")[-1]
                    )
                    checksum = calculate_checksum_from_bytes(file_bytes)

                # Handle image files (HEIC, JPG, JPEG, PNG)
                elif is_image_file(file):
                    print(f"Processing image file: {file}")

                    image_file_path = file.split(f"{file_bucket_name}/")[-1]
                    original_base_file_name = image_file_path.split("/")[-1]

                    # Download image bytes from GCS
                    image_bytes = get_image_bytes_from_gcs(
                        file_bucket_name, image_file_path
                    )

                    # Convert image to PDF
                    pdf_bytes = convert_image_to_pdf(image_bytes, original_base_file_name)

                    # Create new PDF filename
                    pdf_base_file_name = f"{remove_file_extension(original_base_file_name)}.pdf"
                    pdf_file_path = f"{get_path_and_file_name(image_file_path)[0]}/{pdf_base_file_name}" if get_path_and_file_name(image_file_path)[0] else pdf_base_file_name

                    # Upload converted PDF to GCS
                    storage_client = storage.Client()
                    bucket = storage_client.bucket(file_bucket_name)
                    pdf_blob = bucket.blob(pdf_file_path)
                    pdf_blob.upload_from_string(pdf_bytes, content_type='application/pdf')

                    # Set variables for further processing
                    pdf_gcs_uri = f"gs://{file_bucket_name}/{pdf_file_path}"
                    file_bytes = pdf_bytes
                    checksum = calculate_checksum_from_bytes(file_bytes)

                    print(f"Successfully converted {original_base_file_name} to {pdf_base_file_name}")

                # Handle Excel files
                elif file.lower().endswith(('.xlsx', '.xls')):
                    print(f"Processing Excel file: {file}")

                    excel_file_path = file.split(f"{file_bucket_name}/")[-1]
                    original_base_file_name = excel_file_path.split("/")[-1]
                    file_type = "excel_converted"

                    # Set variables for further processing
                    pdf_base_file_name = f"{remove_file_extension(original_base_file_name)}.pdf"
                    pdf_file_path = f"{get_path_and_file_name(excel_file_path)[0]}/{pdf_base_file_name}" if get_path_and_file_name(excel_file_path)[0] else pdf_base_file_name

                    # Convert Excel to PDF
                    print(f"Converting Excel file to PDF: {original_base_file_name}")

                    # Create GCS client for processing bucket since Excel file is there
                    processing_gcs_client = GCSFileManager(bucket=PROCESSING_BUCKET)

                    converted_pdf_uri = convert_excel_to_pdf_in_pipeline(
                        gcs_client=processing_gcs_client,
                        excel_file_path=excel_file_path,
                        output_path=pdf_file_path
                    )

                    if converted_pdf_uri:
                        # Update variables for PDF processing
                        pdf_gcs_uri = converted_pdf_uri
                        pdf_file_path = pdf_file_path
                        print(f"PDF GCS URI set to: {pdf_gcs_uri}")

                        # Get PDF bytes for checksum calculation using the processing bucket client
                        pdf_bytes = processing_gcs_client.get_file_bytes(pdf_file_path)
                        if pdf_bytes:
                            file_bytes = pdf_bytes
                            checksum = calculate_checksum_from_bytes(file_bytes)
                            print(f"Successfully converted {original_base_file_name} to {pdf_base_file_name}")

                            # Create filetype.json for Excel processed files
                            filetype_data = {
                                "file_type": "excel_processed",
                                "processor_type": "excel_extractor"
                            }

                            # Upload filetype.json to the same directory as the PDF
                            filetype_json_path = f"{get_path_and_file_name(pdf_file_path)[0]}/filetype.json" if get_path_and_file_name(pdf_file_path)[0] else "filetype.json"
                            print(f"Creating filetype.json at path: {filetype_json_path}")
                            processing_gcs_client.upload_bytes(
                                file_path=filetype_json_path,
                                data=json.dumps(filetype_data, indent=2).encode('utf-8'),
                                content_type='application/json'
                            )
                            print(f"Successfully created filetype.json: {filetype_json_path}")

                        else:
                            print(f"Error: Could not retrieve converted PDF bytes for {pdf_base_file_name}")
                            # Set file_bytes to None to avoid UnboundLocalError
                            file_bytes = None
                            checksum = None
                    else:
                        print(f"Error: Failed to convert Excel file {original_base_file_name} to PDF")
                        # Continue processing but mark as failed
                        file_type = "excel_conversion_failed"
                        # Set file_bytes to None to avoid UnboundLocalError
                        file_bytes = None
                        checksum = None
                        # Ensure pdf_gcs_uri is None so it gets caught by the validation check
                        pdf_gcs_uri = None

                elif file.lower().endswith(".docx"):
                    print(f"Processing DOCX file: {file}")

                    docx_file_path = file.split(f"{file_bucket_name}/")[-1]
                    original_base_file_name = docx_file_path.split("/")[-1]

                    # Download DOCX bytes from GCS
                    docx_bytes = get_image_bytes_from_gcs(
                        file_bucket_name, docx_file_path
                    )

                    # Convert DOCX to PDF
                    pdf_bytes = convert_docx_to_pdf(docx_bytes, original_base_file_name)

                    # Create new PDF filename
                    pdf_base_file_name = f"{remove_file_extension(original_base_file_name)}.pdf"
                    pdf_file_path = f"{get_path_and_file_name(docx_file_path)[0]}/{pdf_base_file_name}" if get_path_and_file_name(docx_file_path)[0] else pdf_base_file_name

                    # Upload converted PDF to GCS
                    storage_client = storage.Client()
                    bucket = storage_client.bucket(file_bucket_name)
                    pdf_blob = bucket.blob(pdf_file_path)
                    pdf_blob.upload_from_string(pdf_bytes, content_type='application/pdf')

                    # Set variables for further processing
                    pdf_gcs_uri = f"gs://{file_bucket_name}/{pdf_file_path}"
                    file_bytes = pdf_bytes
                    checksum = calculate_checksum_from_bytes(file_bytes)

                    print(f"Successfully converted {original_base_file_name} to {pdf_base_file_name}")

                # Handle JSON files
                elif file.lower().endswith(".json"):

                    # json_file_path = file.split(f"{file_bucket_name}/")[-1]
                    json_gcs_uri = file

            # Check that both a PDF/image and JSON were found in the zip file
            if pdf_gcs_uri is None or json_gcs_uri is None:

                # this will print File copied from ...
                exception_gcs_uri = gcs_client.copy_file(
                    source_gcs_uri=gcs_file_uri,
                    destination_bucket_name=PROCESSING_BUCKET,
                    destination_folder_name="exceptions",
                )

                return handle_exception(
                    task_client=task_client,
                    fs_class=fs_class,
                    big_query_client=big_query_client,
                    gcs_file_uri=exception_gcs_uri,
                    base_file_name=base_file_name,
                    path=path,
                    json_gcs_uri=json_gcs_uri,
                    bucket_name=bucket_name,
                    create_time=create_time,
                    num_of_pages=None,
                    checksum=None,
                    duplicate_override=duplicate_override,
                    exception_type="Missing a PO file (PDF, DOCX, Excel, or image) or JSON file in the ZIP. Email cannot be sent.",
                    destination_folder=exception_folder,
                )

            # Step 3: Check for duplicates in Firestore
            duplicate_query = {
                "file_checksum": [{"operator": "==", "value": checksum}],
                "status": [{"operator": "in", "value": ["In Progress", "Complete"]}],
            }
            duplicate_check = fs_class.get_filtered_collection(
                FIRESTORE_COLLECTION, duplicate_query
            )

            # Handle case where file_bytes might be None (Excel conversion failed)
            if file_bytes is not None:
                num_of_pages = get_number_of_pages(file_bytes)
            else:
                num_of_pages = None

            is_duplicate = True if len(duplicate_check) > 0 else False

            # Handle documents exceeding page limit by updating batch flag
            if num_of_pages is not None and num_of_pages > 15:
                batch_document = True

            # Step 4: Insert record into Firestore
            document_insert = {
                "file_checksum": checksum,
                "file_name": pdf_base_file_name,
                "file_path": pdf_file_path,
                "json_gcs_uri": json_gcs_uri,
                "bucket": bucket_name,
                "ingestion_timestamp": create_time,
                "num_of_pages": num_of_pages,
                "status": "In Progress",
                "retry": duplicate_override,
            }
            # Only add file_type for Excel files
            if 'file_type' in locals() and file_type == "excel_converted":
                document_insert["file_type"] = file_type
            firestore_id = fs_class.create_document(
                FIRESTORE_COLLECTION, insert_dict=document_insert
            )

            print(f"Firestore ID for {pdf_base_file_name}: {firestore_id}")

            # Step 4.1: Insert record into BigQuery
            big_query_object = {
                "parent_firestore_id": firestore_id,
                "parent_gcs_uri": pdf_gcs_uri,
                "exception_type": "In Progress - Cloud Function Insert",
                "num_pages": num_of_pages,
                "retry": False,
                "upload_timestamp": datetime.now(timezone.utc).isoformat(),
            }

            big_query_client.insert_rows(BIGQUERY_TABLE, [big_query_object])

            # Step 5: Copy the files to the processing bucket
            dest_directory = f"{firestore_id}/parent_document"

            print("Copying files to processing bucket...")
            print(f"PDF URI: {pdf_gcs_uri}")
            print(f"ZIP URI: {json_gcs_uri}")

            gcs_client.copy_file(
                source_gcs_uri=pdf_gcs_uri,
                destination_bucket_name=PROCESSING_BUCKET,
                destination_folder_name=dest_directory,
            )
            gcs_client.copy_file(
                source_gcs_uri=json_gcs_uri,
                destination_bucket_name=PROCESSING_BUCKET,
                destination_folder_name=dest_directory,
            )

            # Copy filetype.json if it exists (for Excel processed files)
            if 'file_type' in locals() and file_type == "excel_converted":
                # Get the directory path from the PDF file path
                pdf_dir_path = get_path_and_file_name(pdf_file_path)[0]
                # Remove 'uncompressed/' prefix if it exists to avoid double path
                if pdf_dir_path.startswith('uncompressed/'):
                    pdf_dir_path = pdf_dir_path.replace('uncompressed/', '', 1)
                filetype_gcs_uri = f"gs://{PROCESSING_BUCKET}/uncompressed/{pdf_dir_path}/filetype.json"
                gcs_client.copy_file(
                    source_gcs_uri=filetype_gcs_uri,
                    destination_bucket_name=PROCESSING_BUCKET,
                    destination_folder_name=dest_directory,
                )
                print(f"Copied filetype.json to: {dest_directory}")

            # Step 6: Trigger the workflow
            message = {
                "status": "In Progress",
                "firestore_id": firestore_id,
                "num_of_pages": num_of_pages,
                "gcs_uri": f"gs://{PROCESSING_BUCKET}/{dest_directory}/{pdf_base_file_name}",
                "file_name": pdf_base_file_name,
                "file_path": f"{dest_directory}/{pdf_base_file_name}",
                "json_gcs_uri": json_gcs_uri,
                "bucket": PROCESSING_BUCKET,
                "file_checksum": checksum,
                "created_at": create_time,
                "ingestion_timestamp": create_time,
                "retry": duplicate_override,
                "is_duplicate": is_duplicate,
                "batch_process": batch_document,
            }
            # Only add file_type for Excel files
            if 'file_type' in locals() and file_type == "excel_converted":
                message["file_type"] = file_type

            message_json = json.dumps(message)
            message_base64 = base64.b64encode(message_json.encode("utf-8")).decode(
                "utf-8"
            )

            task_client.create_task(
                url=WORKFLOW_INVOCATION_URL, payload={"data": message_base64}
            )

            # This line is for local testing
            return "Success", 200

        # input is not a supported file type
        else:
            exception_gcs_uri = gcs_client.copy_file(
                source_gcs_uri=gcs_file_uri,
                destination_bucket_name=PROCESSING_BUCKET,
                destination_folder_name="exceptions",
            )

            return handle_exception(
                task_client=task_client,
                fs_class=fs_class,
                big_query_client=big_query_client,
                gcs_file_uri=exception_gcs_uri,
                base_file_name=base_file_name,
                path=path,
                json_gcs_uri=json_gcs_uri,
                bucket_name=bucket_name,
                create_time=create_time,
                num_of_pages=None,
                checksum=None,
                duplicate_override=duplicate_override,
                exception_type="Input file is not a supported file type (ZIP only).",
                destination_folder=exception_folder,
            )

    # something breaks in the code above
    except Exception as e:

        stack_trace = traceback.format_exc()

        print(f"Error: {e}")
        print(stack_trace)

        exception_gcs_uri = gcs_client.copy_file(
            source_gcs_uri=gcs_file_uri,
            destination_bucket_name=PROCESSING_BUCKET,
            destination_folder_name="exceptions",
        )

        return handle_exception(
            task_client=task_client,
            fs_class=fs_class,
            big_query_client=big_query_client,
            gcs_file_uri=exception_gcs_uri,
            base_file_name=base_file_name,
            path=path,
            json_gcs_uri=None,
            bucket_name=bucket_name,
            create_time=create_time,
            num_of_pages=None,
            checksum=None,
            duplicate_override=duplicate_override,
            destination_folder=exception_folder,
            log_message=str(e),
            exception_type=str(e),
            stack_trace=stack_trace,
        )
