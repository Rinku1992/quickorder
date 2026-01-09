from google.cloud import storage

storage_client = storage.Client()

def get_pdf_bytes_from_gcs(bucket_name, file_path):
    """Reads the PDF file from GCS as a byte string."""
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(file_path)
    file_bytes = blob.download_as_bytes()
    print(f"Read {len(file_bytes)} bytes from {file_path}")
    return file_bytes

def copy_file_to_staging(source_file_path, source_bucket_name, destination_file_path, destination_bucket_name):
    """Copies a file to a folder"""
    source_bucket = storage_client.bucket(source_bucket_name)
    source_blob = source_bucket.blob(source_file_path)
    destination_bucket = storage_client.bucket(destination_bucket_name)
    destination_blob = destination_bucket.blob(destination_file_path)
    destination_blob.rewrite(source_blob)
    return