import hashlib
import os
import re
from datetime import datetime
from typing import Any, Dict
import json
from config import get_settings
from google.cloud import storage
from google.cloud import secretmanager


settings = get_settings()


def get_date_from_datetime_str(timestamp_str):
    if timestamp_str is None:
        return None
    if timestamp_str.endswith("Z"):
        datetime_obj = datetime.strptime(timestamp_str, "%Y-%m-%dT%H:%M:%S.%fZ")
    else:
        datetime_obj = datetime.strptime(timestamp_str, "%Y-%m-%dT%H:%M:%S.%f")

    # Extract the date
    date_only = datetime_obj.date()

    return date_only


def calculate_checksum_from_bytes(file_bytes):
    """Calculates the checksum (SHA-256) of a byte string."""
    sha256_hash = hashlib.sha256()
    sha256_hash.update(file_bytes)
    return sha256_hash.hexdigest()


def get_base_file_name(file_name):
    file_name = os.path.basename(file_name)
    return file_name


def get_path_and_file_name(file_name):
    path = os.path.dirname(file_name)
    base_file_name = os.path.basename(file_name)
    return path, base_file_name


def remove_file_extension(file_name):
    return os.path.splitext(file_name)[0]


def create_gcs_uri(bucket, file_path):
    return f"gs://{bucket}/{file_path}"


def extract_file_path(gcs_uri: str) -> str:
    """
    Extract the file path from a GCS URI.

    Example URI: 'gs://bucket-name/folder/subfolder/file.json'
    Extracted file path: 'folder/subfolder/file.json'

    :param gcs_uri: The GCS URI to extract the file path from.
    :return: The file path as a string.
    """
    # Regex pattern for GCS URI: gs://bucket-name/file_path
    pattern = r"^gs://[^/]+/(.+)$"

    match = re.match(pattern, gcs_uri)
    if not match:
        raise ValueError(f"Invalid GCS URI format: {gcs_uri}")

    # Extract and return the file path
    file_path = match.group(1)
    return file_path


def parse_gcs_uri(gcs_uri):
    # Regex pattern for GCS URI
    pattern = r"^gs://([^/]+)/(.+)$"

    match = re.match(pattern, gcs_uri)
    if not match:
        raise ValueError(f"Invalid GCS URI format: {gcs_uri}")

    bucket = match.group(1)
    file_path = match.group(2)

    return bucket, file_path


def get_path_without_file(file_path):
    return os.path.dirname(file_path)


def get_project_id():
    try:
        storage_client = storage.Client()
        return storage_client.project
    except Exception as e:
        print(f"Error retrieving project ID: {e}")
        return None


# Exceptions utils functions
# ================================


def split_confidence_check(confidence: float, threshold: float) -> bool:
    """Checks if the confidence score is above the threshold.

    Args:
        confidence: The confidence score to check.
        threshold: The threshold to compare the confidence score against.

    Returns:
        A boolean indicating if the confidence score is above the threshold.
    """
    return confidence >= threshold


def text_confidence_check(data: Dict[str, Any]) -> bool:
    """Checks if the confidence score of the text is above the threshold.

    Args:
        data: The data to check the confidence score of.

    Returns:
        A boolean indicating if the confidence score of the text is above the threshold.
    """
    # Check if any confidence score is below a threshold
    for item in data:
        if item.get("confidence", 1) < 0.5:  # Assuming confidence is a key in data
            return False
    return True


def is_low_confidence(data):
    # Check if any confidence score is below a threshold
    for item in data:
        if item.get("confidence", 1) < 0.5:  # Assuming confidence is a key in data
            return True
    return False

def get_json_from_gcs(gcs_uri: str) -> dict:
    """
    Fetch JSON content from Google Cloud Storage.

    Args:
        gcs_uri (str): The GCS URI in the format gs://bucket_name/path/to/file.json

    Returns:
        dict: Parsed JSON content from the file.
    """
    # Extract bucket name and file path from GCS URI
    if not gcs_uri.startswith("gs://"):
        raise ValueError("Invalid GCS URI. Must start with 'gs://'")

    split_uri = gcs_uri.replace("gs://", "").split("/", 1)
    bucket_name, blob_path = split_uri[0], split_uri[1]

    client = storage.Client()
    bucket = client.get_bucket(bucket_name)
    blob = bucket.blob(blob_path)
    content = blob.download_as_text()

    return json.loads(content)

def get_secret(secret_name: str) -> str:
    """Retrieve secret value from Google Cloud Secret Manager."""
    client = secretmanager.SecretManagerServiceClient()
    secret_path = f"projects/{settings.PROJECT_NUMBER}/secrets/{secret_name}/versions/latest"
    
    response = client.access_secret_version(name=secret_path)
    return response.payload.data.decode("UTF-8")