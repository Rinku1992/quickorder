from typing import Dict, List

from pydantic import BaseModel


class SplitDetails(BaseModel):
    type: str
    start_page: int
    end_page: int
    confidence: float


class ChildDocument(BaseModel):
    split: SplitDetails


class DocumentInfo(BaseModel):
    gcs_uri: str
    document_dict: dict
    children: List[ChildDocument]


class DocAISplitterResponse(BaseModel):
    status: str
    documents: List[DocumentInfo]
