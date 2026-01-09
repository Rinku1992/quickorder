from pydantic import BaseModel


class WorkflowFailureResponse(BaseModel):
    status: str
    firestore_id: str
    parent_pdf_metadata_insert: dict
