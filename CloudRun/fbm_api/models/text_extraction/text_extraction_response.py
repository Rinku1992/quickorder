from pydantic import BaseModel
from typing import List


class ChildDocumentMetadata(BaseModel):
    bucket: str
    doc_obj_path: str
    parsed_output_path: str
    firestore_id: str


class TextExtractionResponse(BaseModel):
    status: str
    parent_gcs_uri: str
    firestore_id: str
    children: List[ChildDocumentMetadata]
