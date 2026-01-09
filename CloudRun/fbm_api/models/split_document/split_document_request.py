from pydantic import BaseModel


class SplitDocumentRequest(BaseModel):
    firestore_id: str
    gcs_uri: str
    num_pages: int
    retry: bool
