from typing import List, Optional

from models import SplitterChildMetadata
from pydantic import BaseModel


class TextExtractionRequest(BaseModel):
    status: str
    parent_firestore_id: str
    parent_gcs_uri: str
    json_gcs_uri: str
    children: List[SplitterChildMetadata]
