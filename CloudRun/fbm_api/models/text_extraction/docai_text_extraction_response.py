from pydantic import BaseModel, Field
from typing import Optional, List

class Document(BaseModel):
    gcs_uri: str
    docai: Optional[dict] = Field(default=None, description="Full document object from DocAI output.")
    extraction: Optional[dict] = Field(default=None, description="Extracted data from the document object.")

class DocAITextExtractionResponse(BaseModel):
    status: str
    documents: List[Optional[Document]]