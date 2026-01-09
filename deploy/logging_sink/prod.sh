gcloud logging sinks create purchase_order_pipeline_errors \
bigquery.googleapis.com/projects/proj-myfbm-quickorder-prod/datasets/po_extractions_dev \
--log-filter='SEARCH("`error_type`") severity>=ERROR'