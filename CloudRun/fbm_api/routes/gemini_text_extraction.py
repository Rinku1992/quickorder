import traceback
from typing import List
import time

from config import get_settings
from fastapi import APIRouter, status

from logging_config import log_default, log_error
from models import (
    GeminiTextExtractionRequest,
    GeminiTextExtractionResponse,
    ResponseEntry,
)

from utils import process_document_fields_with_gemini

settings = get_settings()
router = APIRouter()


def _gemini_text_extraction(
    gemini_text_extraction_request: GeminiTextExtractionRequest,
):
    """
    Overview:
        Processes a text extraction request using Gemini to generate structured outputs
        from OCR and entity data. Handles errors gracefully and returns structured results.

    Arguments:
        gemini_text_extraction_request (GeminiTextExtractionRequest):
            Includes the following fields:
            - gcs_uri: GCS URI of the document.
            - project_id: GCP project ID.
            - doc_ai_ocr_text: OCR text from Document AI.
            - doc_ai_entities: Extracted entities from Document AI.
            - structured_output_dict: Configuration for structured output generation.

    Returns:
        GeminiTextExtractionResponse: On success, a response object with structured data.
        dict: On failure, a dictionary with error details including status, log_message,
              error_type, and stack_trace.
    """
    # Parse request json to extract required fields
    gcs_uri = gemini_text_extraction_request.gcs_uri
    doc_ai_ocr_text = gemini_text_extraction_request.doc_ai_ocr_text
    doc_ai_entities = gemini_text_extraction_request.doc_ai_entities
    structured_output_dict = gemini_text_extraction_request.structured_output_dict
    multimodal = gemini_text_extraction_request.multimodal

    try:

        result = process_document_fields_with_gemini(
            gcs_uri=gcs_uri,
            project_id=settings.PROJECT_ID,
            vertex_location=settings.VERTEX_LOCATION,
            model_name=settings.GEMINI_MODEL_NAME,
            doc_ai_entities=doc_ai_entities,
            doc_ai_ocr_text=doc_ai_ocr_text,
            structured_output_dict=structured_output_dict,
            multimodal=multimodal,
        )

        response = GeminiTextExtractionResponse(
            status="success",
            gemini_output=ResponseEntry(input=result["input"], output=result["output"]),
        )

        return response

    except Exception as e:
        stack_trace = traceback.format_exc()
        log_error(
            function_name="_gemini_text_extraction",
            endpoint="gemini_text_extraction",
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


def multi_gemini_request_call(
    gemini_extraction_requests: List[GeminiTextExtractionRequest],
    max_retries: int = 3,  # Maximum retries per request
    retry_delay: float = 2.0,  # Delay between retries (in seconds)
):
    """
    Calls the Gemini text extraction method for multiple configurations.
    If a request fails (response is a dictionary), it retries that specific request.

    Arguments:
        gemini_extraction_requests (List[GeminiTextExtractionRequest]): List of extraction requests.
        max_retries (int): Maximum number of retry attempts per request (default: 3).
        retry_delay (float): Delay (in seconds) between retries (default: 2.0).

    Returns:
        List: A list of successful Gemini responses or failure responses for each request.
    """
    gemini_responses = []

    for gemini_text_extraction_request in gemini_extraction_requests:
        attempt = 0
        while attempt < max_retries:
            response = _gemini_text_extraction(gemini_text_extraction_request)

            # If response is not a dictionary (failure), consider it a success
            if not isinstance(response, dict) or response.get("status") != "failed":
                gemini_responses.append(response)
                break  # Move to the next request

            # If the response is a dictionary and failed, retry
            print(f"Request failed. Retrying... (Attempt {attempt + 1}/{max_retries})")
            attempt += 1
            time.sleep(retry_delay)

        if attempt == max_retries:
            print(f"Request failed after {max_retries} retries. Skipping.")
            gemini_responses.append({"status": "failed", "error": response})

    return gemini_responses


@router.post(
    path="/gemini_text_extraction",
    status_code=status.HTTP_200_OK,
)
def gemini_text_extraction(gemini_text_extraction_request: GeminiTextExtractionRequest):
    """
    Overview:

    Arguments:
        gemini_text_extraction_request (GeminiTextExtractionRequest): The request object.

    Returns:
        JSONResponse: A JSON response containing
    """
    response = _gemini_text_extraction(gemini_text_extraction_request)
    return response
