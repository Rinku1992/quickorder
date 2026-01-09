import os
import sys
import json
import time
import argparse

# Get the directory of the current script
current_dir = os.path.dirname(os.path.abspath(__file__))

# Move one level up to the parent directory
parent_dir = os.path.abspath(os.path.join(current_dir, os.pardir))

# Add the parent directory to sys.path
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

import traceback
from datetime import datetime, timezone

from config import get_settings
from services import FirestoreClass, GCSFileManager, BigQueryManager
from utils import get_base_file_name, parse_gcs_uri

settings = get_settings()


def delete_document_firestore_ids(file_names, bq_client, firestore_client):

    # Create bigquery query to get all firestore IDs for the files run through the workflow
    query_file_names = ", ".join(f"'{uri}'" for uri in file_names)

    query = f"""
        SELECT ppm.parent_firestore_id, cpm.child_firestore_id 
        FROM {settings.PROJECT_ID}.{settings.BIGQUERY_DATASET}.{settings.PARENT_METADATA_TABLE} ppm
        LEFT JOIN {settings.PROJECT_ID}.{settings.BIGQUERY_DATASET}.{settings.CHILD_METADATA_TABLE} cpm
        ON ppm.parent_firestore_id = cpm.parent_firestore_id
        WHERE REGEXP_EXTRACT(ppm.parent_gcs_uri, r'([^/]+)\\.[^.]+$') in ({query_file_names})
    """

    result = bq_client.query_table(query)

    for doc in result:
        parent_firestore_id = doc["parent_firestore_id"]
        child_firestore_id = doc["child_firestore_id"]

        firestore_client.delete_document("fbm_po_files", parent_firestore_id)
        if child_firestore_id:
            firestore_client.delete_document("fbm_po_child_files", child_firestore_id)


def delete_test_records_from_bq(file_names, bq_client):
    try:
        # organize file_names in sql syntax list string format
        query_file_names = ", ".join(f"'{uri}'" for uri in file_names)

        # Get parent_firestore_ids of documents
        firestore_id_query = f"""
            SELECT parent_firestore_id FROM `{settings.PROJECT_ID}.{settings.BIGQUERY_DATASET}.{settings.PARENT_METADATA_TABLE}`
            WHERE REGEXP_EXTRACT(parent_gcs_uri, r'([^/]+)\\.[^.]+$') in ({query_file_names})
        """

        print(firestore_id_query)

        firestore_ids = bq_client.query_table(firestore_id_query)

        print("Retrieved test documnet parent firestore_ids\n")

    except Exception as e:
        print(f"Error getting firestore_ids from BQ: {e}")
        print(traceback.format_exc())
        # return False

    try:

        # Organize firestore_ids in sql syntax list string format
        firestore_ids = ", ".join(
            f"'{doc['parent_firestore_id']}'" for doc in firestore_ids
        )

        print("Parent Firestore IDs:", firestore_ids)

        # Delete records from child_pdf_metadata_table
        child_delete_query = f"""
            DELETE FROM `{settings.PROJECT_ID}.{settings.BIGQUERY_DATASET}.{settings.CHILD_METADATA_TABLE}`
            WHERE parent_firestore_id in ({firestore_ids})

        """
        bq_client.query_table(child_delete_query)

        print("Deleted child records from BQ\n")
    except Exception as e:
        print(f"Error deleting child records from BQ: {e}")
        print(traceback.format_exc())
        # return False

    try:

        # Delete records from parent_pdf_metadata_table
        query = f"""
            DELETE FROM `{settings.PROJECT_ID}.{settings.BIGQUERY_DATASET}.{settings.PARENT_METADATA_TABLE}`
            WHERE REGEXP_EXTRACT(parent_gcs_uri, r'([^/]+)\\.[^.]+$') in ({query_file_names})

        """

        bq_client.query_table(query)

        print("Deleted parent records from BQ")

        return True

    except Exception as e:
        print(f"Error deleting test records from BQ: {e}")
        print(traceback.format_exc())
        return False


def check_document_results(file_names, bq_client):

    time.sleep(60)  # Wait for the documents to be processed

    num_docs = len(file_names)
    query_file_names = ", ".join(f"'{uri}'" for uri in file_names)

    query = f"""
        SELECT ppm.parent_firestore_id, ppm.parent_gcs_uri, cpm.child_firestore_id, cpm.child_gcs_uri 
        FROM {settings.PROJECT_ID}.{settings.BIGQUERY_DATASET}.{settings.PARENT_METADATA_TABLE} ppm
        LEFT JOIN {settings.PROJECT_ID}.{settings.BIGQUERY_DATASET}.{settings.CHILD_METADATA_TABLE} cpm
        ON ppm.parent_firestore_id = cpm.parent_firestore_id
        WHERE REGEXP_EXTRACT(parent_gcs_uri, r'([^/]+)\\.[^.]+$') in ({query_file_names}) 
    """
    print("\n")
    print(query)
    print("\n")

    result = bq_client.query_table(query)

    bq_found_docs = len(result)

    while bq_found_docs < num_docs:

        result = bq_client.query_table(query)

        bq_found_docs = len(result)

        if bq_found_docs < num_docs:
            print(
                f"Only found {bq_found_docs} documents in BQ, waiting 10 seconds before trying again"
            )
            time.sleep(10)

    return result


# Example usage
if __name__ == "__main__":

    """
    Overview: Recopy in the CF trigger bucket files to run through the pipeline. Certain files are expected to fail at different stages of the pipeline.

    1. Initalize clients
    2. Clear out firestore collections so checksum doesn't trigger duplicate
    3. Recopy files to trigger CF
    4. Query BigQuery to get the document status after executing through the pipeline
    """

    # Argument parser setup
    parser = argparse.ArgumentParser(description="Run Cloud Function trigger pipeline.")
    parser.add_argument(
        "--restart_firestore_collections",
        action="store_false",
        help="Clear Firestore collections before processing (default: False).",
    )

    args = parser.parse_args()
    restart_firestore_collections = args.restart_firestore_collections

    gcs_client = GCSFileManager(bucket="66-cloud-function-testing")
    firestore_client = FirestoreClass(
        database=settings.FIRESTORE_DATABASE, project_id=settings.PROJECT_ID
    )
    bq_client = BigQueryManager(dataset_id=settings.BIGQUERY_DATASET)

    # Clears firestore collections so we don't trigger duplicate from checksum
    # if restart_firestore_collections:
    #     firestore_client.clear_collection_documents("fbm_po_files")
    #     firestore_client.clear_collection_documents("fbm_po_child_files")

    # These files are setup where the key is the source file and the value is the destination file
    zip_src_files = [
        "gs://66-cloud-function-testing/245010295-00.zip",  # Basic zip file that will be processed successfully
        "gs://66-cloud-function-testing/cf_fail_test.zip",  # Zip missing a JSON that will fail CF
        "gs://66-cloud-function-testing/failure_cloud_function.zip",  # Trigger cloud-function failure
        "gs://66-cloud-function-testing/failure_split_document.zip",  # Trigger split-document failure
        "gs://66-cloud-function-testing/failure_text_extraction.zip",  # Trigger text-extraction failure
        "gs://66-cloud-function-testing/failure_write_to_bigquery.zip",  # Trigger write-to-bigquery failure
    ]

    # Krishnan failed zip files
    zip_src_files += [
        "gs://66-cloud-function-testing/krishnan_failed_uploads/FBM-03118001.zip",
        # "gs://66-cloud-function-testing/krishnan_failed_uploads/FBM-03118003.zip",
        # "gs://66-cloud-function-testing/krishnan_failed_uploads/FBM-03118005.zip",
        # "gs://66-cloud-function-testing/krishnan_failed_uploads/FBM-03118007.zip",
        # "gs://66-cloud-function-testing/krishnan_failed_uploads/FBM-03118009.zip",
        # "gs://66-cloud-function-testing/krishnan_failed_uploads/FBM-03118011.zip",
    ]

    zip_src_files += krishnan_files

    file_names = [file_path.split("/")[-1].split(".")[0] for file_path in zip_src_files]

    file_names = []
    for gcs_uri in zip_src_files:

        _, file_path = parse_gcs_uri(gcs_uri)

        # Upload a file to GCS
        gcs_client.copy_file(
            gcs_uri,
            settings.GCS_INTAKE_BUCKET,
            "test_document_process",
        )

        file_names += [file_path.split("/")[-1].split(".")[0]]

    # delete_test_records_from_bq(file_names, bq_client)
