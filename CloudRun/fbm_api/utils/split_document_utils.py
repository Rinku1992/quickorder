import io
import logging
from typing import Dict, List, Optional

import PyPDF2
from config import get_settings
from utils import calculate_checksum_from_bytes, parse_gcs_uri, split_confidence_check, get_path_and_file_name

settings = get_settings()


def read_pdf_from_gcs(gcs_client, parent_file_path: str) -> Optional[PyPDF2.PdfReader]:
    """Reads a PDF file from Google Cloud Storage.

    Args:
        gcs_client: The Google Cloud Storage client.
        parent_file_path: The path to the parent PDF file in GCS.

    Returns:
        A PdfReader object if the PDF is successfully read, None otherwise.
    """
    try:
        pdf_bytes = gcs_client.get_file_bytes(parent_file_path)
        pdf_reader = PyPDF2.PdfReader(io.BytesIO(pdf_bytes))
        return pdf_reader
    except PyPDF2.errors.PdfReadError as e:
        logging.error(f"Could not read PDF {parent_file_path}: {e}")
        return None


def process_child_document(
    pdf_reader: PyPDF2.PdfReader,
    child_doc: dict,
    parent_id: str,
    idx: int,
    target_path: str,
    gcs_client,
    parent_gcs_uri: str,
) -> Dict[str, str]:
    """Processes a child document, creates the PDF and split JSON, and returns the file mapping.

    Args:
        pdf_reader: The PdfReader object for the parent PDF.
        child_doc: The dictionary containing details of the child document.
        parent_id: The ID of the parent document.
        idx: The index of the child document.
        target_path: The target path for storing the child document.
        gcs_client: The Google Cloud Storage client.

    Returns:
        A dictionary containing the URIs and checksum of the created child document.
    """
    child_doc_details = child_doc["split"]
    child_name = f"{parent_id}_{idx}"
    child_path = f"{target_path}/{child_doc_details['type']}/{child_name}"

    # # Exception check if split is within confidence threshold. If under threshold then have destination be in an exceptions folder.
    # if split_confidence_check(
    #     child_doc_details["confidence"], settings.SPLIT_CONFIDENCE_THRESHOLD
    # ):
    #     child_path = f"{target_path}/{child_doc_details['type']}/{child_name}"
    # else:
    #     logging.info(
    #         f"Split confidence for {child_doc_details['type']} is below threshold. Writing to exceptions."
    #     )
    #     child_path = (
    #         f"{target_path}/exceptions/{child_doc_details['type']}/{child_name}"
    #     )

    # Create the child PDF and get its URI and checksum
    pdf_gcs_uri, checksum = create_page_pdf(
        pdf_reader=pdf_reader,
        child_file_path=f"{child_path}/{child_name}.pdf",
        gcs_client=gcs_client,
        page_info=child_doc_details,
    )

    # Upload the split JSON and get its URI
    split_gcs_uri = gcs_client.upload_data(
        file_path=f"{child_path}/split.json", data=child_doc_details
    )

    # Copy filetype.json to child document folder if it exists (for Excel processed files)
    try:
        parent_doc_path = parse_gcs_uri(parent_gcs_uri)[1]
        parent_dir = get_path_and_file_name(parent_doc_path)[0]
        filetype_source_path = f"{parent_dir}/filetype.json"
        
        # Check if filetype.json exists in parent directory
        if gcs_client._bucket.blob(filetype_source_path).exists():
            filetype_dest_path = f"{child_path}/filetype.json"
            gcs_client._bucket.copy_blob(
                gcs_client._bucket.blob(filetype_source_path),
                gcs_client._bucket,
                filetype_dest_path
            )
            print(f"Copied filetype.json to child document: {filetype_dest_path}")
    except Exception as e:
        print(f"Could not copy filetype.json to child document: {e}")

    child_doc["pdf_uri"] = pdf_gcs_uri
    child_doc["split_uri"] = split_gcs_uri
    child_doc["pdf_checksum"] = checksum

    return child_doc


def generate_and_upload_child_pdfs(
    children: List[dict],
    parent_id: str,
    parent_gcs_uri: str,
    target_path: str,
    gcs_client,
) -> Optional[List[Dict[str, str]]]:
    """Creates split PDFs from a parent PDF and uploads them to Google Cloud Storage.

    Args:
        children: A list of dictionaries containing details of the child documents.
        parent_id: The ID of the parent document.
        parent_gcs_uri: The URI of the parent PDF in GCS.
        target_path: The target path for storing the child documents.
        gcs_client: The Google Cloud Storage client.

    Returns:
        A list of dictionaries containing the URIs and checksums of the created child documents, or None if an error occurs.
    """
    # Parse the GCS URI to get the file path
    parent_file_path = parse_gcs_uri(parent_gcs_uri)[1]

    # Read the parent PDF from GCS
    pdf_reader = read_pdf_from_gcs(gcs_client, parent_file_path)
    if not pdf_reader:
        return None

    child_doc_metadata = []
    # Process each child document
    for idx, child_doc in enumerate(children):
        child_doc = process_child_document(
            pdf_reader, child_doc, parent_id, idx, target_path, gcs_client, parent_gcs_uri
        )
        child_doc_metadata.append(child_doc)

    return child_doc_metadata


def create_page_pdf(pdf_reader, child_file_path, gcs_client, page_info):
    """
    Extracts specified pages from a PDF, creates a new PDF with those pages, and uploads it to Google Cloud Storage (GCS).

    Args:
        pdf_reader (PyPDF2.PdfReader): The PDF reader object containing the original PDF.
        child_file_path (str): The file path where the new PDF will be saved.
        gcs_client (GCSClient): The GCS client used to upload the new PDF.
        page_info (dict): A dictionary containing the start and end pages to extract.
                          Example: {"start_page": 0, "end_page": 5}

    Returns:
        tuple: A tuple containing the GCS URI of the uploaded PDF and its checksum.

    Raises:
        IndexError: If the specified page range is out of bounds of the original PDF.
    """

    # Extract the specified pages
    start_page = page_info.get("start_page", 0)
    end_page = page_info.get("end_page", 0)

    pdf_writer = PyPDF2.PdfWriter()
    for page_num in range(start_page, end_page + 1):
        try:
            pdf_writer.add_page(pdf_reader.pages[page_num])
        except IndexError:
            logging.error(
                f"Page {page_num + 1} does not exist in the PDF {child_file_path}. Skipping."
            )
            continue

    # Write the extracted pages to a byte stream
    output_pdf_stream = io.BytesIO()
    pdf_writer.write(output_pdf_stream)
    output_pdf_stream.seek(0)  # Rewind the stream to the beginning

    output_pdf_bytes = output_pdf_stream.getvalue()  # Get the bytes of the new PDF
    checksum = calculate_checksum_from_bytes(output_pdf_bytes)

    # Upload the extracted PDF back to GCS
    split_gcs_uri = gcs_client.upload_data(
        file_path=child_file_path, data=output_pdf_stream.getvalue()
    )

    print(f"Extracted pages saved to {child_file_path} in bucket {gcs_client._bucket}")

    return split_gcs_uri, checksum


def check_duplicates(metadata_maps, firestore_instance, retry: bool):
    """Checks for duplicate PDFs based on their checksums.

    Args:
        metadata_maps: A list of dictionaries containing URIs and checksums of the PDFs.
        firestore_instance: The Firestore instance to query for duplicates.
        retry: A boolean indicating if this is a retry attempt.

    Returns:
        The updated list of URIs with duplicate status.
    """
    seen_checksums = set()
    for metadata_map in metadata_maps:
        checksum = metadata_map["pdf_checksum"]
        if checksum in seen_checksums:
            metadata_map["duplicate"] = True

        else:
            seen_checksums.add(checksum)
            metadata_map["duplicate"] = False

    for metadata_map in metadata_maps:
        if metadata_map["duplicate"]:
            continue
        if (
            check_firestore_for_duplicates(
                metadata_map["pdf_checksum"], firestore_instance
            )
            and not retry
        ):
            metadata_map["duplicate"] = True

    return metadata_maps


def check_firestore_for_duplicates(checksum, firestore_instance):
    """Checks Firestore for duplicates based on the checksum.

    Args:
        checksum: The checksum of the PDF to check for duplicates.
        firestore_instance: The Firestore instance to query for duplicates.

    Returns:
        A boolean indicating if duplicates were found.
    """
    duplicate_query = {
        "file_checksum": [
            {"operator": "==", "value": checksum},
        ],
        "status": [
            {"operator": "in", "value": ["In Progress", "Complete"]},
        ],
    }
    duplicate_check = firestore_instance.get_filtered_collection(
        settings.FIRESTORE_CHILD_COLLECTION, duplicate_query
    )

    return len(duplicate_check) > 0


def create_firestore_entries(
    metadata_maps, parent_firestore_id: str, firestore_instance
):
    """Creates new Firestore entries for the PDFs.

    Args:
        uris: A list of dictionaries containing URIs, checksums of the PDFs, and PDF type.
        firestore_id: The Firestore ID of the parent document.
        firestore_instance: The Firestore instance to create new documents.

    Returns:
        The updated list of URIs with Firestore IDs.
    """
    for metadata_map in metadata_maps:
        document_insert = {
            "file_checksum": metadata_map["pdf_checksum"],
            "parent_firestore_id": parent_firestore_id,
            "document_type": metadata_map["split"]["type"],
            "pdf_uri": metadata_map["pdf_uri"],
            "duplicate": metadata_map["duplicate"],
            "status": "In Progress",
        }

        firestore_id = firestore_instance.create_document(
            settings.FIRESTORE_CHILD_COLLECTION, insert_dict=document_insert
        )
        metadata_map["firestore_id"] = firestore_id

    return metadata_maps
