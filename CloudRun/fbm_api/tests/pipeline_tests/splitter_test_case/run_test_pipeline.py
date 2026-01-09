import os
import sys
import importlib
import traceback

# Get the directory of the current script
current_dir = os.path.dirname(os.path.abspath(__file__))

# Move two levels up to get the project root
project_root = os.path.abspath(
    os.path.join(current_dir, os.pardir, os.pardir, os.pardir)
)
# Ensure the project root is in sys.path
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# Now, re-import the specific class from the updated module
from services import DocumentAIClient, GCSFileManager
from utils import extract_file_path

import json
import tempfile
import zipfile
from config import get_settings
from tqdm import tqdm

settings = get_settings()


def get_document_uri(bucket_name: str, base_name: str, prefix: str = ""):
    """
    Finds the first occurrence of a PDF file in a GCS bucket that matches the given base file name.

    Args:
        bucket_name (str): The name of the GCS bucket.
        base_name (str): The base file name to search for.
        prefix (str): The prefix (subdirectory path) to search within.

    Returns:
        str: The full GCS path of the first matching PDF file, or None if not found.
    """
    from google.cloud import storage

    client = storage.Client()
    bucket = client.bucket(bucket_name)

    for prefix in [
        "Scenario5",
        "Scenario4",
        "Scenario3",
        "Scenario2",
        "Scenario1",
        "Multi-Page-POs",
    ]:

        print("Prefix: ", prefix)
        blobs = bucket.list_blobs(prefix=prefix)  # Use prefix to filter results

        subfolders = set()  # Store detected subfolders

        for blob in blobs:
            name = blob.name[len(prefix) :]  # Get relative path inside current prefix

            if base_name in name and name.lower().endswith(
                ".pdf"
            ):  # Case-insensitive PDF check
                return f"gs://{bucket_name}/{blob.name}"  # Return first match

        # # Recursively search inside detected "subfolders"
        # for folder in sorted(subfolders):  # Sorting ensures predictable traversal order

        #     print(folder)
        #     found_file = get_document_uri(bucket_name, base_name, prefix=folder)
        #     if found_file:
        #         return found_file  # Return first match found in subdirectories

    return None


def get_test_doc_uris_json(document_list, json_path, recreate_json=False):
    """
    Retrieves document URIs and writes them to a JSON file. If the JSON already exists, it is read and returned.

    Args:
        document_list (list): List of document dictionaries containing "display_name".
        json_path (str): Path to save or read the JSON file.
        recreate_json (bool, optional): Whether to regenerate the JSON even if it exists. Defaults to False.

    Returns:
        dict: A dictionary with document display names as keys and their URIs as values.
    """

    # If JSON exists and we are NOT forcing recreation, return its contents
    if os.path.exists(json_path) and not recreate_json:
        print(f"JSON file exists: {json_path}. Loading existing data.")
        with open(json_path, "r", encoding="utf-8") as json_file:
            return json.load(json_file)

    test_doc_uris = {}

    # Process documents and retrieve URIs
    for document in tqdm(document_list, desc="Getting Test Doc URIs", unit="doc"):
        doc_uri = get_document_uri(
            bucket_name=settings.GCS_TRAIN_DOC_BUCKET,
            base_name=document["display_name"],
        )

        if doc_uri:
            test_doc_uris[document["display_name"]] = doc_uri

    print(f"Found {len(test_doc_uris)} unique test documents.")

    # Save results to JSON
    with open(json_path, "w", encoding="utf-8") as json_file:
        json.dump(test_doc_uris, json_file, indent=4)

    print(f"JSON saved at: {json_path}")
    return test_doc_uris


import os
import json
import tempfile
import zipfile
from tqdm import tqdm


def process_and_upload_test_docs(test_doc_uris, gcs_client, json_template):
    """
    Processes and uploads test documents by:
    - Downloading PDFs from GCS.
    - Creating associated JSON metadata files.
    - Packaging both into ZIP archives.
    - Uploading ZIPs to GCS and copying them to a destination.

    Args:
        test_doc_uris (dict): Dictionary of display names to GCS URIs.
        gcs_client (object): GCS client with download, upload, and copy methods.
        json_template (dict): JSON template to include in each ZIP.

    Returns:
        list: List of successfully copied ZIP file URIs.
    """

    sucess_test_docs = []
    failed_test_docs = []

    for _, doc_uri in tqdm(
        test_doc_uris.items(), desc="Copying Test Docs to Intake", unit="doc"
    ):

        file_name = os.path.basename(doc_uri)  # Extract filename, e.g., "document.pdf"
        zip_file_name = file_name.split(".")[0] + ".zip"  # ZIP filename
        json_file_name = file_name.split(".")[0] + ".json"  # JSON filename

        with tempfile.TemporaryDirectory() as temp_dir:
            pdf_path = os.path.join(temp_dir, file_name)
            json_path = os.path.join(temp_dir, json_file_name)
            zip_path = os.path.join(temp_dir, zip_file_name)

            # Download file as bytes
            pdf_content = gcs_client.download_file(extract_file_path(doc_uri))
            if pdf_content is None:
                raise FileNotFoundError(f"Failed to download PDF: {doc_uri}")

            # Write the PDF file locally
            with open(pdf_path, "wb") as pdf_file:
                pdf_file.write(pdf_content)

            # Write the JSON metadata file
            with open(json_path, "w") as json_file:
                json.dump(json_template, json_file, indent=4)
                json_file.flush()  # Ensure all data is written
                os.fsync(json_file.fileno())  # Force filesystem sync

            # Verify JSON was written correctly
            with open(json_path, "r") as json_file:
                json_contents = json.load(json_file)

            # Ensure JSON file exists before adding to ZIP
            if not os.path.exists(json_path):
                raise FileNotFoundError(
                    f"JSON file missing before zipping: {json_path}"
                )

            # Create ZIP archive with both files
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
                zipf.write(pdf_path, arcname=file_name)
                zipf.write(json_path, arcname=json_file_name)

            # Verify JSON exists inside the ZIP
            with zipfile.ZipFile(zip_path, "r") as zipf:
                if json_file_name not in zipf.namelist():
                    raise ValueError(
                        f"JSON file {json_file_name} is missing inside the ZIP"
                    )

            # Upload ZIP to source bucket
            source_zip_uri = f"gs://{settings.GCS_TRAIN_DOC_BUCKET}/zipped_docs/splitter_test_set/{zip_file_name}"

            with open(zip_path, "rb") as zip_file:
                gcs_client.upload_file(
                    "zipped_docs/splitter_test_set", zip_file, zip_file_name
                )

            # Copy ZIP to destination bucket
            copy_result = gcs_client.copy_file(
                source_gcs_uri=source_zip_uri,
                destination_bucket_name=settings.GCS_INTAKE_BUCKET,
                destination_folder_name="test_document_process/splitter_test_set",
                print_destination=False,
            )

            if not copy_result:
                failed_test_docs.append(source_zip_uri)
            else:
                sucess_test_docs.append(copy_result)

    print(f"Successfully processed {len(sucess_test_docs)} documents.")
    if failed_test_docs:
        print(f"Failed to process {len(failed_test_docs)} documents.")

    return sucess_test_docs, failed_test_docs


def send_test_docs_to_pipeline(document_list):
    """
    Sends a list of test documents to the pipeline for processing.
    Ensures each document is wrapped in a ZIP containing a PDF and a JSON.

    Args:
        document_list (List[dict]): A list of dictionaries containing document metadata.

    Returns:
        List[str]: A list of GCS URIs for the test document ZIPs.
    """

    gcs_client = GCSFileManager(settings.GCS_TRAIN_DOC_BUCKET)
    test_set_uris = []

    # Load JSON template from file
    script_dir = os.path.dirname(
        os.path.abspath(__file__)
    )  # Get current script directory
    json_template_path = os.path.join(script_dir, "test_header.json")

    try:
        with open(json_template_path, "r") as json_file:
            json_template = json.load(json_file)
    except Exception as e:
        raise FileNotFoundError(f"Failed to load JSON template: {e}")

    test_doc_uris = get_test_doc_uris_json(
        document_list=document_list,
        json_path="tests/pipeline_tests/splitter_test_case/test_doc_uris.json",
        recreate_json=False,
    )

    sucess_test_docs, failed_test_docs = process_and_upload_test_docs(
        test_doc_uris=test_doc_uris, gcs_client=gcs_client, json_template=json_template
    )

    return sucess_test_docs, failed_test_docs


if __name__ == "__main__":
    doc_ai = DocumentAIClient(
        project_id=settings.PROJECT_ID,
        location=settings.LOCATION,
        processor_id=settings.SPLITTER_PROCESSOR_ID,
    )

    # Step 1: Get test set document IDs
    test_document_ids = doc_ai.get_labeled_document_uris(split_type="test")

    print(f"Number of test documents: {len(test_document_ids)}")

    # Step 2: Send test set documents to pipeline
    test_set_uris, failed_test_docs = send_test_docs_to_pipeline(test_document_ids)
    if failed_test_docs != []:
        print(f"Failed to send {failed_test_docs} test documents to pipeline.")
    print(f"{len(test_set_uris)} test documents sent to pipeline.")
