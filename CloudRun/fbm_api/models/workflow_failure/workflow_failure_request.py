from pydantic import BaseModel
from typing import Optional


class WorkflowFailureRequest(BaseModel):
    firestore_id: str
    gcs_uri: str
    json_gcs_uri: Optional[str] = None
    num_pages: Optional[int] = None
    retry: bool
    error: dict
    failure_point: str
