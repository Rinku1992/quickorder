import traceback

# from config import get_settings
from fastapi import APIRouter, status
from logging_config import log_default, log_error
from models import DocAITextExtractionRequest, DocAITextExtractionResponse
from utils import extract_values_from_documents

# settings = get_settings()
router = APIRouter()


def _perform_text_extraction(docai_text_extraction_request: DocAITextExtractionRequest):
    """
    Overview:
        Extracts text and structured values from a document using the DocAI processor.
        Parses the input request to retrieve document details, processes the document using
        an AI model, and constructs a response with the extracted data.

    Arguments:
        docai_text_extraction_request (DocAITextExtractionRequest): The request object containing details
                                                                    such as GCS URI, project ID, processor
                                                                    model ID and version, normalized fields,
                                                                    and batch processing flag.

    Returns:
        DocAITextExtractionResponse: If successful, returns a response object containing extracted text,
                                      structured values, and metadata for each document.
        dict: If an error occurs, returns a dictionary with error status, message, type, and stack trace.
    """
    # Parse request json to extract required fields
    gcs_uri = docai_text_extraction_request.gcs_uri
    project_id = docai_text_extraction_request.project_id
    processor_model_id = docai_text_extraction_request.processor_model_id
    processor_model_version_id = (
        docai_text_extraction_request.processor_model_version_id
    )
    normalized_fields = docai_text_extraction_request.normalized_fields
    batch_processing = docai_text_extraction_request.batch

    try:
        # Step 1: Extract text from the documents
        document_object_list = extract_values_from_documents(
            pdf_uri=gcs_uri,
            project_id=project_id,
            processor_model_id=processor_model_id,
            processor_version_id=processor_model_version_id,
            normalized_fields=normalized_fields,
            batch=batch_processing,
        )

        if isinstance(
            document_object_list, dict
        ):  # If the response is an error message
            return document_object_list
        else:

            # Step 2: Construct the response payload (using original code)
            response_payload = DocAITextExtractionResponse(
                status="success",
                documents=[
                    {
                        "gcs_uri": doc["pdf_uri"],
                        "extraction": doc["parsed_output"],
                        "docai": {
                            key: doc["document_dict"][key]
                            for key in ["entities", "text"]
                            if key in doc["document_dict"]
                        },
                    }
                    for doc in document_object_list
                ],
            )

            return response_payload

    except Exception as e:
        stack_trace = traceback.format_exc()
        log_error(
            function_name="docai_text_extraction_route",
            endpoint="docai_text_extraction",
            log_message=str(e),
            error_type=type(e).__name__,
            stack_trace=stack_trace,
        )
        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
        }


@router.post(
    path="/docai_text_extraction",
    status_code=status.HTTP_200_OK,
)
def perform_text_extraction(docai_text_extraction_request: DocAITextExtractionRequest):
    """
    Overview:
        Handles the HTTP POST request for text extraction using the Document AI processor.
        Delegates the actual processing to the `_perform_text_extraction` function
        and returns the response.

    Arguments:
        docai_text_extraction_request (DocAITextExtractionRequest): The request object containing input parameters
                                                                    such as GCS URI, project ID, processor model ID,
                                                                    and normalized fields.

    Returns:
        JSONResponse: A JSON response containing extracted text and structured document details
                      or error information in case of failure.
    """
    response = _perform_text_extraction(docai_text_extraction_request)
    return response
