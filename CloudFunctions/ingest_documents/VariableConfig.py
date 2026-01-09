import os

ENVIRONMENT = os.getenv("ENV", "dev")

# Project Level Variables
PROJECT_ID = f"proj-myfbm-quickorder-{ENVIRONMENT}"

# # Big Query Variables
BIGQUERY_DATASET = f"po_extractions_{ENVIRONMENT}"
BIGQUERY_TABLE = "parent_pdf_metadata_cf"

# Firestore variables
FIRESTORE_DATABASE = "fbm-purchase-orders"
FIRESTORE_COLLECTION = "fbm_po_files"

# Cloud Task Variables
CLOUD_TASK_LOC = "us-west1"
CLOUD_TASK_QUEUE = "processing-workflow-queue"

# Workflow Variables
WORKFLOW_INVOCATION_URL = f"https://workflowexecutions.googleapis.com/v1/projects/proj-myfbm-quickorder-{ENVIRONMENT}/locations/us-west1/workflows/po-processing-workflow/executions"
WORKFLOW_INVOCATION_SA = (
    f"workflow-invoker@proj-myfbm-quickorder-{ENVIRONMENT}.iam.gserviceaccount.com"
)

# GCS Variables
HANDOFF_BUCKET = f"st-fbm-us-ap-po-client-handoff-{ENVIRONMENT}"
PROCESSING_BUCKET = f"st-fbm-us-ap-po-client-processing-{ENVIRONMENT}"


