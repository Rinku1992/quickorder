import os
from functools import lru_cache
from typing import List

from constants import (
    ADDRESSES_TO_PARSE,
    EXTRACTION_DOCUMENT_TYPES,
    NORMALIZED_FIELDS,
    REQUIRED_FIELDS,
    STRUCTURED_QUERIES,
    VALID_GEMINI_MODELS,
)
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

version = os.getenv("VERSION", "deployed")


class Settings(BaseSettings):
    PROJECT_ID: str = Field(..., env="PROJECT_ID")
    PROJECT_NUMBER: str = Field(..., env="PROJECT_NUMBER")
    DOCAI_PROJECT_ID: str = Field(..., env="DOCAI_PROJECT_ID")

    # Project Level Variables
    LOCATION: str = Field(..., env="LOCATION")
    DEPLOYMENT: str = Field(..., env="DEPLOYMENT")
    REGION: str = Field(..., env="REGION")

    # Processor Config Variables
    EXTRACTOR_PROCESSOR_ID: str = Field(..., env="EXTRACTOR_PROCESSOR_ID")
    EXTRACTOR_PROCESSOR_VERSION_ID: str = Field(
        ..., env="EXTRACTOR_PROCESSOR_VERSION_ID"
    )
    HEADER_NOTES_LABEL: str = Field(..., env="HEADER_NOTES_LABEL")
    SPLITTER_PROCESSOR_ID: str = Field(..., env="SPLITTER_PROCESSOR_ID")
    SPLITTER_PROCESSOR_VERSION_ID: str = Field(..., env="SPLITTER_PROCESSOR_VERSION_ID")
    
    # Excel-specific Processor Config Variables
    EXCEL_EXTRACTOR_PROCESSOR_ID: str = Field(..., env="EXCEL_EXTRACTOR_PROCESSOR_ID")
    EXCEL_EXTRACTOR_PROCESSOR_VERSION_ID: str = Field(
        ..., env="EXCEL_EXTRACTOR_PROCESSOR_VERSION_ID"
    )

    # Firestore Config Variables
    FIRESTORE_DATABASE: str = Field(..., env="FIRESTORE_DATABASE")
    FIRESTORE_PARENT_COLLECTION: str = Field(..., env="FIRESTORE_PARENT_COLLECTION")
    FIRESTORE_CHILD_COLLECTION: str = Field(..., env="FIRESTORE_CHILD_COLLECTION")

    # Gemini Config Variables
    GEMINI_PROJECT_NUMBER: str = Field(..., env="GEMINI_PROJECT_NUMBER")
    GEMINI_ENDPOINT_NUMBER: str = Field(..., env="GEMINI_ENDPOINT_NUMBER")
    GEMINI_PROJECT_ID: str = Field(..., env="GEMINI_PROJECT_ID")
    GEMINI_MODEL_NAME: str = Field(..., env="GEMINI_MODEL_NAME")

    VERTEX_LOCATION: str = Field(..., env="VERTEX_LOCATION")

    # GCS Buckets
    HANDOFF_PROCESSED_FOLDER: str = Field(..., env="HANDOFF_PROCESSED_FOLDER")
    HANDOFF_EXCEPTIONS_FOLDER: str = Field(..., env="HANDOFF_EXCEPTIONS_FOLDER")
    HANDOFF_DUPLICATES_FOLDER: str = Field(..., env="HANDOFF_DUPLICATES_FOLDER")
    GCS_INTAKE_BUCKET: str = Field(..., env="GCS_INTAKE_BUCKET")
    GCS_HANDOFF_BUCKET: str = Field(..., env="GCS_HANDOFF_BUCKET")
    GCS_PROCESSING_BUCKET: str = Field(..., env="GCS_PROCESSING_BUCKET")
    GCS_TRAIN_DOC_BUCKET: str = Field(..., env="GCS_TRAIN_DOC_BUCKET")

    # Bigquery
    BIGQUERY_DATASET: str = Field(..., env="BIGQUERY_DATASET")
    LINES_TABLE: str = Field(..., env="LINES_TABLE")
    HEADER_TABLE: str = Field(..., env="HEADER_TABLE")
    CHILD_METADATA_TABLE: str = Field(..., env="CHILD_METADATA_TABLE")
    PARENT_METADATA_TABLE: str = Field(..., env="PARENT_METADATA_TABLE")

    # URL
    QUICK_ORDERS_URL: str = Field(..., env="QUICK_ORDERS_URL")

    @property
    def REQUIRED_FIELDS(self) -> List[str]:
        return REQUIRED_FIELDS

    @property
    def VALID_GEMINI_MODELS(self) -> List[str]:
        return [
            (
                model.format(
                    GEMINI_PROJECT_NUMBER=self.GEMINI_PROJECT_NUMBER,
                    GEMINI_ENDPOINT_NUMBER=self.GEMINI_ENDPOINT_NUMBER,
                )
                if "projects" in model
                and self.GEMINI_PROJECT_NUMBER
                and self.GEMINI_ENDPOINT_NUMBER
                else model
            )
            for model in VALID_GEMINI_MODELS
        ]

    @property
    def NORMALIZED_FIELDS(self) -> List[str]:
        return NORMALIZED_FIELDS

    @property
    def ADDRESSES_TO_PARSE(self) -> List[str]:
        return ADDRESSES_TO_PARSE

    @property
    def EXTRACTION_DOCUMENT_TYPES(self) -> List[str]:
        return EXTRACTION_DOCUMENT_TYPES

    @property
    def GEMINI_EXTRACTION_CONFIGS(self) -> dict:
        return STRUCTURED_QUERIES

    # Dynamically choose the environment file
    model_config = SettingsConfigDict(
        env_file=".env.DEV" if version == "local" else ".env"
    )

    # Bloomreach configuration details
    BLOOMREACH_ACCOUNT_ID: str = Field(..., env="BLOOMREACH_ACCOUNT_ID")
    BLOOMREACH_DOMAIN_KEY: str = Field(..., env="BLOOMREACH_DOMAIN_KEY")
    BLOOMREACH_STAGING_EP: str = Field(..., env="BLOOMREACH_STAGING_EP")

    # Dev Test Email
    DEV_TEST_EMAIL: str = Field(..., env="DEV_TEST_EMAIL")
    
    # Prod Alert Email
    ALERT_EMAIL: str = Field(..., env="ALERT_EMAIL")


@lru_cache
def get_settings():
    return Settings()
