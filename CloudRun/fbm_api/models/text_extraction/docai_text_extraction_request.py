from typing import List, Optional
from pydantic import BaseModel


class DocAITextExtractionRequest(BaseModel):
    gcs_uri: str
    project_id: str
    processor_model_id: str
    processor_model_version_id: str
    normalized_fields: Optional[List[str]] = []
    batch: bool
