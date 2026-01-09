CREATE OR REPLACE TABLE `proj-myfbm-quickorder-dev.po_extractions_dev.parent_pdf_metadata_api` (
    PRIMARY KEY(parent_firestore_id) NOT ENFORCED,
    parent_firestore_id STRING NOT NULL OPTIONS(description="Firestore ID for parent PDF"),
    parent_gcs_uri STRING NOT NULL OPTIONS(description="GCS location for parent PDF"),
    exception_type STRING OPTIONS(description="Name of failure or warning if any occur"),
    num_pages INTEGER OPTIONS(description="Number of pages in PDF"),
    retry BOOLEAN NOT NULL OPTIONS(description="Whether the job was from a PDF in the retry folder in the landing zone"),
    upload_timestamp TIMESTAMP NOT NULL OPTIONS(description="Timestamp when data for PDF was written to BigQuery")
);


CREATE OR REPLACE TABLE `proj-myfbm-quickorder-dev.po_extractions_dev.parent_pdf_metadata_cf` (
    PRIMARY KEY(parent_firestore_id) NOT ENFORCED,
    parent_firestore_id STRING NOT NULL OPTIONS(description="Firestore ID for parent PDF"),
    parent_gcs_uri STRING NOT NULL OPTIONS(description="GCS location for parent PDF"),
    exception_type STRING OPTIONS(description="Name of failure or warning if any occur"),
    num_pages INTEGER OPTIONS(description="Number of pages in PDF"),
    retry BOOLEAN NOT NULL OPTIONS(description="Whether the job was from a PDF in the retry folder in the landing zone"),
    upload_timestamp TIMESTAMP NOT NULL OPTIONS(description="Timestamp when data for PDF was written to BigQuery")
);
