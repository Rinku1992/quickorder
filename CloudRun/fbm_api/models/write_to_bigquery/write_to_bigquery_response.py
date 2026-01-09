from typing import List, Optional
from pydantic import BaseModel


class WriteToBigQueryResponse(BaseModel):
    status: str
    firestore_id: str
    lines: int
    header: int
    parent_pdf_metadata: int
    child_pdf_metadata: int
