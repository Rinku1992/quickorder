CREATE OR REPLACE TABLE `proj-myfbm-quickorder-dev.po_extractions_dev.child_pdf_metadata` (
    PRIMARY KEY(parent_firestore_id, child_firestore_id) NOT ENFORCED,
    parent_firestore_id STRING NOT NULL OPTIONS(description="firestore id for parent PDF"),
    child_firestore_id STRING NOT NULL OPTIONS(description="firestore id for child PDF (PDF created after splitting)"),
    child_gcs_uri STRING NOT NULL OPTIONS(description="GCS location for child PDF"),, 
    document_type STRING NOT NULL OPTIONS(description="PDF classification (PO, non-PO)"),, 
    document_type_confidence INT64 NOT NULL OPTIONS(description="Model confidence for PDF classification"),, 
    page_start INT64 NOT NULL OPTIONS(description="start page of parent PDF where child PDF begins"),, 
    page_end INT64 NOT NULL OPTIONS(description="end page of parent PDF where child PDF ends"),, 
    exception_type STRING NOT NULL OPTIONS(description="Name of failure or warning if any occur"),, 
)