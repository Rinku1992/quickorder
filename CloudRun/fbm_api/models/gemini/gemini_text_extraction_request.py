from pydantic import BaseModel
from typing import List, Dict, Any, Optional


# Class to represent an example input-output pair
class Example(BaseModel):
    input: str
    output: Dict[str, List[str]]


# Class to represent the structured output dictionary
class StructuredOutputDict(BaseModel):
    doc_ai_field_name: Optional[str] = None
    system_instructions: str
    examples: List[Example]
    response_schema: dict
    response_mime_type: str
    input_prefix: str


# Class to represent the Gemini Text Extraction Request
class GeminiTextExtractionRequest(BaseModel):
    gcs_uri: str
    doc_ai_ocr_text: str
    doc_ai_entities: list
    multimodal: bool = False
    structured_output_dict: StructuredOutputDict
