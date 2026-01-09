from pydantic import BaseModel
from typing import List, Optional
from models.confidence_score import ConfidenceScore


class ExceptionLog(BaseModel):
    document_id: str
    file_name: str
    gcs_location: str
    processing_timestamp: str
    exception_type: str
    failed_fields: List[str] = []
    confidence_scores: List[ConfidenceScore] = []
    document_classification: Optional[str] = None
    classification_confidence: Optional[float] = None
    error_message: Optional[str] = None