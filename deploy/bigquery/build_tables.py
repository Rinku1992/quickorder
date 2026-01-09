import os

import queries
from google.cloud import bigquery

# Determine which configuration to use
env = os.getenv("ENV", "dev")  # Default to 'dev' if ENV is not set

if env == "prod":
    import config_prod as config
else:
    import config_dev as config


def create_dataset_if_not_exists():
    # Initialize BigQuery client
    client = bigquery.Client()

    # Define the dataset ID
    dataset_id = f"{config.PROJECT_ID}.{config.BIGQUERY_DATASET}"

    # Check if the dataset exists
    try:
        client.get_dataset(dataset_id)  # Make an API request.
        print(f"Dataset {dataset_id} already exists.")
    except Exception:
        # Dataset does not exist, create it
        dataset = bigquery.Dataset(dataset_id)
        dataset.location = "US"  # Set the location as needed
        client.create_dataset(dataset)  # Make an API request.
        print(f"Created dataset {dataset_id}.")


def create_table_from_schema(table_id):
    # Create BigQuery pdf_metadata table
    os.system(
        f"bq mk --table {config.PROJECT_ID}:{config.BIGQUERY_DATASET}.{table_id} schemas/{table_id}.json"
    )


def create_view_from_query(view_query, view_name):
    # Initialize BigQuery client
    client = bigquery.Client()

    # Define the view ID
    view_id = f"{config.PROJECT_ID}.{config.BIGQUERY_DATASET}.{view_name}"

    # Check if the view exists
    try:
        client.get_table(view_id)
        # If the view exists, delete it
        client.delete_table(view_id)
        print(f"Deleted existing view {view_id}")
    except Exception as e:
        print(f"View {view_id} does not exist. Proceeding to create a new one.")

    # Create a View object
    view = bigquery.Table(view_id)
    view.view_query = view_query

    # Create the view
    view = client.create_table(view)

    print(f"Created view {view.project}.{view.dataset_id}.{view.table_id}")


def main():
    create_dataset_if_not_exists()
    create_table_from_schema(config.PARENT_PDF_METADATA_API_TABLE)
    create_table_from_schema(config.PARENT_PDF_METADATA_CF_TABLE)
    create_table_from_schema(config.CHILD_PDF_METADATA_TABLE)
    create_table_from_schema(config.HEADER_TABLE)
    create_table_from_schema(config.LINES_TABLE)
    create_view_from_query(
        view_query=queries.PARENT_METADATA_VIEW,
        view_name=config.PARENT_PDF_METADATA_VIEW,
    )
    create_view_from_query(
        view_query=queries.LINES_VIEW,
        view_name=config.LINES_FBM_ITEM_VIEW,
    )


if __name__ == "__main__":
    main()
