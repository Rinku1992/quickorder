from google.cloud import storage

# Initialize the GCS client
client = storage.Client()

# Source and destination bucket names
src_bucket_name = "st-fbm-us-ap-po-client-intake-dev"
src_folder = "test_document_process/text_extractor_test_set"

dest_bucket_name = "st-fbm-us-ap-po-client-intake-dev"
dest_base_folder = "batch_"  # Base folder name


def copy_gcs_folder(src_bucket_name, src_folder, dest_bucket_name, dest_folder):
    """Copies all files from src_folder to dest_folder in GCS."""
    src_bucket = client.bucket(src_bucket_name)
    dest_bucket = client.bucket(dest_bucket_name)

    # List all blobs (files) in the source folder
    blobs = client.list_blobs(src_bucket_name, prefix=src_folder)

    for blob in blobs:
        # Define the destination blob name
        src_filename = blob.name.split("/")[-1]  # Get the file name
        dest_blob_name = f"{dest_folder}/{src_filename}"

        # Copy file from source to destination
        src_blob = src_bucket.blob(blob.name)
        dest_blob = dest_bucket.blob(dest_blob_name)
        dest_blob.rewrite(src_blob)


# Loop through 10 times to create batch_0 to batch_9
for i in range(20):
    dest_folder = f"{dest_base_folder}{i}"
    print(f"Copying files to: {dest_folder}")
    copy_gcs_folder(src_bucket_name, src_folder, dest_bucket_name, dest_folder)
    print(f"Finished copying to {dest_folder}\n")

print("Done! All files copied to batch_0 through batch_9.")
