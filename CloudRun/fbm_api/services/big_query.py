from functools import lru_cache
from typing import List, Dict, Optional

from google.cloud import bigquery
from google.cloud.bigquery import Table, Row

from config import get_settings

settings = get_settings()


@lru_cache
def get_bigquery_client() -> bigquery.Client:
    """
    Function to get the BigQuery client object if it's cached and creates a new client if not
    """
    return bigquery.Client(project=settings.PROJECT_ID)


class BigQueryManager:
    def __init__(self, dataset_id: str):
        self._client = get_bigquery_client()
        self._dataset_id = dataset_id

    def create_table(self, table_id: str, schema: List[bigquery.SchemaField]) -> Table:
        table_ref = self._client.dataset(self._dataset_id).table(table_id)
        table = bigquery.Table(table_ref, schema=schema)
        table = self._client.create_table(table)
        return table

    def insert_rows(self, table_id: str, rows: List[Dict]) -> None:
        table_ref = self._client.dataset(self._dataset_id).table(table_id)
        errors = self._client.insert_rows_json(table_ref, rows)
        if errors:
            raise RuntimeError(f"Failed to insert rows: {errors}")

    def query_table(self, query: str) -> List[Row]:
        query_job = self._client.query(query)
        results = query_job.result()
        return list(results)

    def update_table_schema(
        self, table_id: str, schema: List[bigquery.SchemaField]
    ) -> Table:
        table_ref = self._client.dataset(self._dataset_id).table(table_id)
        table = self._client.get_table(table_ref)
        table.schema = schema
        table = self._client.update_table(table, ["schema"])
        return table

    def delete_table(self, table_id: str) -> None:
        table_ref = self._client.dataset(self._dataset_id).table(table_id)
        self._client.delete_table(table_ref)

    def delete_rows(self, table_id: str, condition: str) -> None:
        query = f"DELETE FROM `{self._dataset_id}.{table_id}` WHERE {condition}"
        query_job = self._client.query(query)
        query_job.result()  # Wait for the job to complete
