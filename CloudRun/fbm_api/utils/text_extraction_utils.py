import logging

from config import get_settings
from utils import get_path_and_file_name, parse_gcs_uri

logging.basicConfig(level=logging.INFO)

settings = get_settings()


def process_split_documents(child_uris_list, gcs_client):
    """Processes each split document using the Document AI API and Gemini (if necessary) and uploads the result to GCS."""
    docai_client, gemini_client = initialize_clients()

    logging.info(f"child_uris_list values: {child_uris_list}")

    for child_uris in child_uris_list:
        process_single_document(child_uris, docai_client, gemini_client, gcs_client)

    return child_uris_list


def initialize_clients():
    from services import DocumentAIClient, GeminiStructuredClient

    docai_client = DocumentAIClient(
        project_id=settings.DOCAI_PROJECT_ID,
        processor_name=settings.EXTRACTOR_PROCESSOR,
        normalized_date_fields=settings.NORMALIZED_FIELDS,
    )

    gemini_client = GeminiStructuredClient(
        vertex_project_id=settings.PROJECT_ID, vertex_location=settings.VERTEX_LOCATION
    )

    return docai_client, gemini_client


def process_single_document(child_uris, docai_client, gemini_client, gcs_client):
    """
    Processes a single document by extracting data using various clients and uploading the results.

    Args:
        child_uris (dict): A dictionary containing URIs of the child documents, with "pdf" as a key.
        docai_client: Client for interacting with the Document AI API.
        gemini_client: Client for interacting with the Gemini API.
        gcs_client: Client for interacting with Google Cloud Storage.

    Returns:
        None
    """
    pdf_uri = child_uris["pdf"]
    child_folder = get_path_and_file_name(parse_gcs_uri(pdf_uri)[1])[0]
    extracted_data = {}

    document_dict, parsed_output = extract_data(docai_client, pdf_uri)
    extracted_data["docai"] = parsed_output

    parsed_addresses = parse_addresses(docai_client, parsed_output, gemini_client)
    if parsed_addresses:
        extracted_data["gemini_address"] = parsed_addresses

    missing_fields = identify_missing_fields(docai_client, parsed_output)
    if missing_fields:
        extracted_data["gemini_missing"] = (
            pdf_uri,
            extracted_data["docai"]["document_text"],
            gemini_client,
        )

    upload_data(gcs_client, child_folder, document_dict, extracted_data, child_uris)


def extract_data(docai_client, pdf_uri):
    document_dict = docai_client.process_document(gcs_uri=pdf_uri)
    parsed_output = docai_client.parse_document_object(document_dict)
    return document_dict, parsed_output


def identify_missing_fields(docai_client, parsed_output):
    missing_fields = docai_client.identify_missing_fields(
        parsed_output["document_entities"], settings.REQUIRED_FIELDS
    )
    return missing_fields


def upload_data(gcs_client, child_folder, document_dict, extracted_data, child_uris):
    docai_file_path = f"{child_folder}/docai.json"
    gcs_client.upload_data(
        file_path=docai_file_path, data=document_dict, return_uri=False
    )

    extractions_file_path = f"{child_folder}/extractions.json"
    gcs_uri = gcs_client.upload_data(
        file_path=extractions_file_path, data=extracted_data
    )
    child_uris["extractions"] = gcs_uri
