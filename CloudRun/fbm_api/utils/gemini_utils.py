import re
import time
import traceback
from typing import Any, Dict, List, Optional
import logging
import pandas as pd

from models import StructuredOutputDict


def normalize_string(s: str) -> str:
    """
    Normalize a string by converting to lowercase, stripping whitespace, and removing non-alphanumeric characters.

    Args:
        s (str): The string to normalize.

    Returns:
        str: The normalized string.
    """
    return re.sub(r"\W+", "", s.lower().strip())


def check_values_in_ocr(parsed_output: Dict[str, Any], ocr_text: str) -> Dict[str, Any]:
    """
    Ensures that the parsed LLM output values are present in the OCR text.

    Args:
        parsed_output (Dict[str, Any]): The parsed fields from the LLM output.
        ocr_text (str): The OCR text to check against.

    Returns:
        Dict[str, Any]: A dictionary of values that are present in the OCR text.
    """

    normalized_text = normalize_string(ocr_text)
    # return {
    #     k: v for k, v in parsed_output.items() if normalize_string(v) in normalized_text
    # }

    filtered_output = {}
    for key, value in parsed_output.items():
        if isinstance(value, list):
            # Keep only the items in the list that are present in the OCR text
            filtered_values = [
                item for item in value if normalize_string(item) in normalized_text
            ]
            filtered_output[key] = filtered_values if filtered_values else []
        else:
            # If it's a string, check it directly
            if normalize_string(value) in normalized_text:
                filtered_output[key] = value

    return filtered_output


def call_llm_and_check_ocr(
    gemini_client,
    generation_config: dict,
    ocr_text: str,
    input_value: str = None,
    use_multimodal: bool = False,
    pdf_uri: str = None,
    max_retries: int = 5,
) -> Dict[str, Any]:
    """
    Calls the appropriate LLM (multi-modal or text-based), performs retries if needed,
    and validates that the parsed values are present in the OCR text.

    Args:
        gemini_client: The LLM client instance used for predictions.
        generation_config (dict): Configuration for the LLM prediction.
        ocr_text (str): The OCR text to validate against.
        input_value (str, optional): The input text for text-based LLM.
        use_multimodal (bool): Whether to use the multi-modal LLM.
        pdf_uri (str, optional): The URI of the PDF for multi-modal LLM.
        max_retries (int): Maximum number of retries for validation.

    Returns:
        Dict[str, Any]: Verified output with fields that are present in the OCR text.
    """
    attempt = 0
    fields_to_add = {}
    parsed_output = None

    if not ocr_text:
        raise ValueError("OCR text must be provided for validation.")

    while attempt < max_retries:
        if use_multimodal:
            if not pdf_uri:
                raise ValueError("pdf_uri must be provided when using multimodal LLM.")
            # Multi-modal LLM prediction
            extracted_fields = gemini_client.multimodal_predict(
                gcs_uri=pdf_uri, generation_config=generation_config
            )
        else:

            if not input_value:
                raise ValueError(
                    "input_value must be provided when using text-based LLM."
                )
            # Text-based LLM prediction
            extracted_fields = gemini_client.text_predict(
                input_value, generation_config=generation_config
            )

        # Process extracted fields based on its type
        if isinstance(extracted_fields, list):
            # Assume list of dictionaries and flatten
            parsed_output = {
                k: v
                for field in extracted_fields
                for k, v in field.items()
                if v != "None"
            }
        elif isinstance(extracted_fields, dict):
            if "error" in extracted_fields.keys():
                logging.error(
                    f"Error in LLM prediction: {extracted_fields['error']}. Retrying..."
                )
            else:
                parsed_output = {
                    k: v for k, v in extracted_fields.items() if v != "None"
                }
        else:
            raise TypeError(
                f"Unexpected type for extracted_fields: {type(extracted_fields)}"
            )

        # Validate parsed output against OCR text
        if parsed_output:

            # Validate parsed outputs against OCR text
            verified_output = check_values_in_ocr(parsed_output, ocr_text)

            # If all values are contained in OCR text, exit loop
            if len(verified_output) == len(parsed_output):
                fields_to_add = verified_output
                break

        # Retry logic
        attempt += 1
        time.sleep(attempt * 2 + 1)  # Exponential backoff
        logging.info(
            f"Attempt {attempt}: Extracted fields [{parsed_output}] did not match OCR text. Retrying..."
        )

    else:
        # After max retries, keep only the values contained in the OCR text
        fields_to_add = check_values_in_ocr(parsed_output, ocr_text)

    return fields_to_add


def format_date_fields(
    missing_fields_output: Dict[str, str], structured_output_dict: StructuredOutputDict
) -> Dict[str, str]:
    """
    Formats date fields in the missing fields output using the `required` key from the response schema.

    Args:
        missing_fields_output (dict): Extracted missing fields.
        structured_output_dict (StructuredOutputDict): Configuration for field types and properties.

    Returns:
        dict: Updated missing fields output with formatted date fields.
    """
    # Extract required fields and properties from the structured output dictionary
    required_fields = structured_output_dict.response_schema.get("required", [])
    field_schema = structured_output_dict.response_schema.get("properties", {})

    # Check for fields that are required and have "date" in their name
    for field_name in required_fields:
        if (
            "date" in field_name.lower()  # Check if 'date' is in the field name
            and field_name
            in missing_fields_output  # Ensure the field exists in the output
        ):
            try:
                # Convert the field to the desired date format
                missing_fields_output[field_name] = pd.to_datetime(
                    missing_fields_output[field_name]
                ).strftime("%Y-%m-%d")
            except Exception as e:
                # Handle any parsing errors by setting the field to None
                missing_fields_output[field_name] = None

    return missing_fields_output


def identify_customer_notes(
    gcs_uri: str,
    project_id: str,
    vertex_location: str,
    model_name: str,
    doc_ai_ocr_text: str,
    structured_output_dict: StructuredOutputDict,
):
    """
    Overview:
        Identifies if a document contains customer item notes or customer header notes and returns a boolean value.

    """

    from services import GeminiStructuredClient

    gemini_client = GeminiStructuredClient(
        vertex_project_id=project_id,
        vertex_location=vertex_location,
        model_name=model_name,
    )

    llm_output = call_llm_and_check_ocr(
        gemini_client=gemini_client,
        generation_config=structured_output_dict.dict(),
        ocr_text=doc_ai_ocr_text,
        pdf_uri=gcs_uri,
        use_multimodal=True,
    )

    return {"input": None, "output": llm_output}


def process_document_fields_with_gemini(
    gcs_uri: str,
    project_id: str,
    vertex_location: str,
    model_name: str,
    doc_ai_ocr_text: str,
    doc_ai_entities: dict,
    doc_ai_target_field: Optional[str] = None,
    structured_output_dict: StructuredOutputDict = None,
    multimodal: bool = False,
):
    """
    Overview:
        Processes document fields using the Document AI API and Gemini to generate
        structured outputs. Supports both multimodal and text-based extraction.

    Arguments:
        gcs_uri (str): GCS URI of the document.
        project_id (str): GCP project ID.
        vertex_location (str): Vertex AI region for Gemini client.
        model_name (str): Model name for Gemini processing.
        doc_ai_ocr_text (str): OCR text output from Document AI.
        doc_ai_entities (dict): Extracted entities from Document AI.
        structured_output_dict (StructuredOutputDict): Configuration for structured output generation.
        multimodal (bool): Flag to indicate if multimodal processing is required (default: False).

    Returns:
        dict: A dictionary containing:
            - input: Original value extracted from OCR or entities.
            - output: Structured output generated by Gemini.
    """
    from services import DocAIMetadataClient, GeminiStructuredClient

    # Initialize clients
    docai_client = DocAIMetadataClient(project_id=project_id)

    gemini_client = GeminiStructuredClient(
        vertex_project_id=project_id,
        vertex_location=vertex_location,
        model_name=model_name,
    )

    field_outputs = {}

    doc_ai_target_field = structured_output_dict.model_dump().get(
        "doc_ai_field_name", None
    )

    input_value = None

    if doc_ai_target_field:
        input_value = docai_client.find_entity(
            doc_ai_entities, entity_type=doc_ai_target_field
        )

    if multimodal:
        # Multimodal processing (text + PDF)
        field_outputs["input"] = None

        field_outputs["output"] = call_llm_and_check_ocr(
            gemini_client=gemini_client,
            generation_config=(
                structured_output_dict.dict() if structured_output_dict else {}
            ),
            ocr_text=doc_ai_ocr_text,
            pdf_uri=gcs_uri,
            use_multimodal=True,
        )

    elif input_value is not None:
        # Standard text-based processing
        field_outputs["input"] = input_value

        field_outputs["output"] = call_llm_and_check_ocr(
            gemini_client=gemini_client,
            generation_config=(
                structured_output_dict.dict() if structured_output_dict else {}
            ),
            ocr_text=doc_ai_ocr_text,
            input_value=input_value,
            use_multimodal=False,
        )

    else:
        raise ValueError(
            "Either multimodal must be enabled or a valid input value must be provided."
        )

    return field_outputs
