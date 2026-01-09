from typing import List

from models import SplitDetails
from pydantic import BaseModel


class SplitterChildMetadata(BaseModel):
    split: SplitDetails
    firestore_id: str
    duplicate: bool
    split_gcs_uri: str
    pdf_gcs_uri: str


class SplitDocumentResponse(BaseModel):
    status: str
    firestore_id: str
    parent_gcs_uri: str
    num_pages: int
    duplicate: bool
    children: List[SplitterChildMetadata]
