from pydantic import BaseModel, EmailStr
from typing import Optional


class SendEmailRequest(BaseModel):
    status: str
    firestore_id: str
    header_json_gcs_uri: Optional[str] = None
