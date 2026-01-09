from typing import List, Dict, Any
from pydantic import BaseModel

from typing import List, Dict, Optional
from pydantic import BaseModel


class ResponseOutput(BaseModel):
    field_name: str
    field_value: Optional[str]  # Value can be a string or None if not present


class ResponseEntry(BaseModel):
    input: Optional[str]  # Original value; None if not provided
    output: Dict[str, Any]  # Key-value pairs of field_name and field_value


class GeminiTextExtractionResponse(BaseModel):
    status: str
    gemini_output: ResponseEntry
