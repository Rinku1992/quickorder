from typing import List, Optional
from pydantic import BaseModel


class WriteToBigQueryRequest(BaseModel):
    status: str
    parent_firestore_id: str
    parent_gcs_uri: str
    retry: bool
    is_duplicate: bool
    header_json_gcs_uri: str
    workflow_to_splitter_response: dict
    workflow_to_text_extraction_response: dict
