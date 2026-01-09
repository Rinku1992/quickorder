import os
import sys
import importlib
import traceback
import uuid

# Get the directory of the current script
current_dir = os.path.dirname(os.path.abspath(__file__))

# Move two levels up to get the project root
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

from config import get_settings

settings = get_settings()


def process_line_items(parsed_entities: dict, document_id: str):

    child_transform = transform_line_data({"extraction": parsed_entities})

    doc_uuid = uuid.uuid4()

    for x in range(len(child_transform)):
        child_transform[x]["document_id"] = document_id
        child_transform[x]["uuid"] = str(doc_uuid)

    return child_transform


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
    doc_ai = DocumentAIClient(
        project_id=settings.PROJECT_ID,
        location=settings.LOCATION,
        processor_id=settings.EXTRACTOR_PROCESSOR_ID,
    )

    big_query_client = BigQueryManager(dataset_id=settings.BIGQUERY_DATASET)

    test_document_ids = doc_ai.get_labeled_document_uris(split_type="test")

    print(f"Number of test documents: {len(test_document_ids)}")
    # print(test_document_ids[0])

    for doc in test_document_ids:
        # test for one document
        test_doc = doc_ai.get_document(unmanaged_doc_id=doc["doc_id"])

        parsed_entities = doc_ai.parse_document_object(test_doc)

        child_transform = process_line_items(parsed_entities, doc["display_name"])

        def remove_confidence_fields(child_transform):
            for item in child_transform:
                keys_to_remove = [key for key in item.keys() if "_confidence" in key]

                if "customer_Item_Notes" in list(item.keys()):
                    keys_to_remove.append("customer_Item_Notes")

                for key in keys_to_remove:
                    del item[key]

            return child_transform

        child_transform = remove_confidence_fields(child_transform)

        bq_table_id = "lines_ground_truth"

        write_results_to_table(
            bq_table_id,
            child_transform,
        )
