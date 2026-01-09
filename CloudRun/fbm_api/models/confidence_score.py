from pydantic import BaseModel

class ConfidenceScore(BaseModel):
    field_name: str
    confidence: float