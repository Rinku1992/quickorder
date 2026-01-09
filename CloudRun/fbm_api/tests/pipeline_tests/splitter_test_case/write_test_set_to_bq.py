import os
import sys
import importlib
import traceback
import uuid

# Get the directory of the current script
current_dir = os.path.dirname(os.path.abspath(__file__))

# Move two levels up to get the project root
# project_root = os.path.abspath(os.path.join(current_dir, os.pardir, os.pardir))
project_root = os.path.abspath(
    os.path.join(current_dir, os.pardir, os.pardir, os.pardir)
)


# Ensure the project root is in sys.path
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# Import the whole services module first
import services

# Reload the services module
importlib.reload(services)

# Now, re-import the specific class from the updated module
from services import DocumentAIClient, GCSFileManager, BigQueryManager
from models import transform_line_data
from google.cloud import bigquery
from utils import get_document_splits


from config import get_settings

settings = get_settings()

splits_schema = [
    {
        "name": "document_id",
        "type": "STRING",
        "mode": "REQUIRED",
    },
    {
        "name": "uuid",
        "type": "STRING",
        "mode": "REQUIRED",
    },
    {
        "name": "document_type",
        "type": "STRING",
        "mode": "REQUIRED",
        "description": "PDF classification (PO, non-PO)",
    },
    {
        "name": "page_start",
        "type": "INTEGER",
        "mode": "REQUIRED",
        "description": "start page of parent PDF where child PDF begins",
    },
    {
        "name": "page_end",
        "type": "INTEGER",
        "mode": "REQUIRED",
        "description": "end page of parent PDF where child PDF ends",
    },
    {
        "name": "parent_num_pages",
        "type": "INTEGER",
        "mode": "REQUIRED",
        "description": "number of pages in parent PDF",
    },
]


def create_bigquery_table_if_not_exists(
    table_id,
    schema,
    dataset_id=settings.BIGQUERY_DATASET,
    project_id=settings.PROJECT_ID,
):
    """
    Creates a BigQuery table if it does not exist.

    :param project_id: GCP Project ID
    :param dataset_id: BigQuery Dataset ID
    :param table_id: BigQuery Table ID
    :param schema: List of bigquery.SchemaField objects defining the table schema
    """
    client = bigquery.Client()

    # Construct the full table reference
    table_ref = f"{project_id}.{dataset_id}.{table_id}"

    try:
        # Check if the table exists
        client.get_table(table_ref)
        print(f"Table {table_ref} already exists.")
    except Exception as e:
        if "Not found" in str(e):
            # Define the table
            table = bigquery.Table(table_ref, schema=schema)

            # Create the table
            client.create_table(table)
            print(f"Table {table_ref} created successfully.")
        else:
            raise  # Raise any other unexpected errors


def process_splits(doc_entities: dict, document_id: str):

    doc_uuid = uuid.uuid4()
    doc_insert = []
    doc_splits = get_document_splits(doc_entities)

    page_length = len(doc_entities["pages"])

    for split in doc_splits:

        doc_insert.append(
            {
                "document_id": document_id,
                "uuid": str(doc_uuid),
                "document_type": split["type"],
                "page_start": split["start_page"],
                "page_end": split["end_page"],
                "parent_num_pages": page_length,
            }
        )
    return doc_insert


def write_results_to_table(table_id, bq_insert_item):
    try:
        big_query_client.insert_rows(table_id, bq_insert_item)

        return len(bq_insert_item)
    except Exception as e:

        stack_trace = traceback.format_exc()

        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
        }


if __name__ == "__main__":

    # Step 0: create bq table for ground truth values
    bq_table_id = "splits_ground_truth"
    create_bigquery_table_if_not_exists(bq_table_id, splits_schema)

    # Step 1: get documentAI test set
    doc_ai = DocumentAIClient(
        project_id=settings.PROJECT_ID,
        location=settings.LOCATION,
        processor_id=settings.SPLITTER_PROCESSOR_ID,
    )

    big_query_client = BigQueryManager(dataset_id=settings.BIGQUERY_DATASET)

    test_document_ids = doc_ai.get_labeled_document_uris(split_type="test")

    print(f"Number of test documents: {len(test_document_ids)}")

    # Upload each document splits to dataset (per schema)
    for doc in test_document_ids:
        # test for one document
        test_doc = doc_ai.get_document(unmanaged_doc_id=doc["doc_id"])

        splits_bq_object = process_splits(test_doc, doc["display_name"])

        write_results_to_table(
            bq_table_id,
            splits_bq_object,
        )
