CREATE OR REPLACE VIEW `proj-myfbm-quickorder-dev.po_extractions_dev.parent_pdf_metadata_view` AS
WITH combined_data AS (
  SELECT *, 'api' AS source FROM `proj-myfbm-quickorder-dev.po_extractions_dev.parent_pdf_metadata_api`
  UNION ALL
  SELECT *, 'cf' AS source FROM `proj-myfbm-quickorder-dev.po_extractions_dev.parent_pdf_metadata_cf`
),
deduplicated AS (
  SELECT 
    *,
    ROW_NUMBER() OVER (PARTITION BY parent_firestore_id ORDER BY upload_timestamp DESC) AS row_number
  FROM combined_data
)
SELECT * EXCEPT(row_number) 
FROM deduplicated
WHERE row_number = 1;
