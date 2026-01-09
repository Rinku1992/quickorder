from typing import Optional, List

from pydantic import BaseModel, Field

from models import HeaderModel, LineItemModel

class Extractions(BaseModel):
    line_items: Optional[List[LineItemModel]] = Field(None, description="List of line items")
    headers: Optional[HeaderModel] = Field(None, description="Headers extracted from the document")

class PdfMetadataChildModel(BaseModel):
    firestore_id: Optional[str] = Field(None, description="Firestore ID of the child document")
    document_id: Optional[str] = Field(None, description="Unique identifier for the child document")
    checksum: Optional[str] = Field(None, description="Checksum of the child document")
    gcs_uri: Optional[str] = Field(None, description="Google Cloud Storage URI of the child document")
    exception_type: Optional[str] = Field(None, description="Exception type (if applicable)")
    start_page: Optional[int] = Field(None, description="Start page of the child document")
    end_page: Optional[int] = Field(None, description="End page of the child document")
    extractions: Optional[Extractions] = Field(None, description="Extraction results from the document")

class PdfMetadata(BaseModel):
    parent_firestore_id: Optional[str] = Field(None, description="Parent Firestore ID")
    parent_document_id: Optional[str] = Field(None, description="Parent document ID")
    checksum: Optional[str] = Field(None, description="Checksum of the PDF file")
    retry: Optional[bool] = Field(None, description="Retry flag")
    gcs_uri: Optional[str] = Field(None, description="Google Cloud Storage URI of the parent document")
    child: Optional[List[PdfMetadataChildModel]] = Field(None, description="List of child document metadata")
    upload_timestamp: Optional[str] = Field(None, description="Timestamp when the PDF was uploaded/processed")