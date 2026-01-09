from functools import lru_cache
from typing import BinaryIO, Optional, Dict, Union
import json
import os
import re
import mimetypes
from zipfile import ZipFile
from zipfile import is_zipfile
import io

from google.cloud import storage
from google.cloud.storage import Blob
from VariableConfig import PROJECT_ID

from utils import remove_file_extension
import traceback


@lru_cache
def get_cloud_storage_client() -> storage.Client:
    """
    Function to get the Cloud Storage client object if it's cached and creates a new client if not
    """
    return storage.Client(project=PROJECT_ID)


class GCSFileManager:
    def __init__(self, bucket: str):
        self._client = get_cloud_storage_client()
        self._bucket: storage.Bucket = self._client.bucket(bucket)

    @staticmethod
    def parse_gcs_uri(gcs_uri: str):
        """
        Parse GCS URI and return the bucket and file path.
        Example URI: 'gs://source-bucket-name/folder/subfolder/file.json'
        Returns: (bucket_name, file_path)
        """
        pattern = r"^gs://([^/]+)/(.+)$"
        match = re.match(pattern, gcs_uri)
        if not match:
            raise ValueError(f"Invalid GCS URI format: {gcs_uri}")
        bucket_name = match.group(1)
        file_path = match.group(2)
        return bucket_name, file_path

    def _list_files(self, directory_path: str) -> list[Blob]:
        blobs = self._bucket.list_blobs(prefix=directory_path)
        return list(blobs)

    def upload_file(self, path: str, file: BinaryIO, file_name: str) -> None:
        blob = self._bucket.blob(f"{path}/{file_name}")
        if blob.exists():
            # TODO: what should happen if a file already exists?
            return None
        blob.upload_from_file(file)

    def download_file(
        self, file_path: str, file_format: str = "bytes"
    ) -> Optional[Union[bytes, dict, list]]:
        blob = self._bucket.blob(file_path)
        if not blob.exists():
            # TODO: what should happen if a file doesn't exist?
            return None
        if file_format == "json":
            return json.loads(blob.download_as_text())
        else:
            return blob.download_as_bytes()

    def copy_file(
        self,
        source_gcs_uri: str,
        destination_bucket_name: str,
        destination_folder_name: str,
    ):
        """
        Copy a file from a source GCS URI to a destination bucket and folder.
        :param source_gcs_uri: GCS URI of the source file
        :param destination_bucket_name: Name of the destination GCS bucket
        :param destination_folder_name: Folder in the destination bucket
        """
        # Parse the source GCS URI
        source_bucket_name, source_file_path = self.parse_gcs_uri(source_gcs_uri)

        # Get the source bucket and blob
        source_bucket = self._client.bucket(source_bucket_name)
        source_blob = source_bucket.blob(source_file_path)

        if not source_blob.exists():
            raise FileNotFoundError(f"Source file {source_gcs_uri} does not exist.")

        # Build the destination file path, placing the file inside the destination folder
        file_name = os.path.basename(source_file_path)
        destination_file_path = os.path.join(destination_folder_name, file_name)

        # Get the destination bucket
        destination_bucket = self._client.bucket(destination_bucket_name)

        # Copy the blob from the source bucket to the destination bucket and folder
        source_bucket.copy_blob(source_blob, destination_bucket, destination_file_path)

        # Delete the source blob
        # source_blob.delete()

        # Construct the new GCS URI
        new_gcs_uri = f"gs://{destination_bucket_name}/{destination_file_path}"

        print(f"File copied from {source_gcs_uri} to {new_gcs_uri}")

        return new_gcs_uri

    def unzip_files(self, gcs_uri: str, dest_bucket_name: str = None) -> list[str]:

        bucket_name, file_name = self.parse_gcs_uri(gcs_uri)
        bucket = self._client.get_bucket(bucket_name)

        blob = bucket.blob(file_name)

        if blob.name.endswith(".zip"):
            file = bucket.blob(blob.name)

            file_uris = []
            try:
                zipbytes = io.BytesIO(file.download_as_string())
                if is_zipfile(zipbytes):
                    with ZipFile(zipbytes, "r") as selected_zip:
                        for files_in_zip in selected_zip.namelist():

                            if "__MACOSX/" not in files_in_zip:
                                with selected_zip.open(
                                    files_in_zip
                                ) as file_in_zip:  # Open in binary mode
                                    if dest_bucket_name:
                                        dest_bucket = self._client.bucket(
                                            dest_bucket_name
                                        )
                                    else:
                                        dest_bucket = bucket
                                        dest_bucket_name = bucket_name

                                    blob_new = dest_bucket.blob(
                                        f"uncompressed/{remove_file_extension(blob.name)}/{files_in_zip}"
                                    )

                                    # Ensure the file is read into a BytesIO object that supports tell()
                                    file_content = io.BytesIO(file_in_zip.read())
                                    file_content.seek(
                                        0
                                    )  # Reset pointer before uploading

                                    blob_new.upload_from_file(file_content)

                                    file_uris.append(
                                        f"gs://{dest_bucket_name}/{blob_new.name}"
                                    )

                return file_uris

            except Exception as e:
                print(f"{blob.name} not supported: {e}")
                traceback.print_exc()
                return []

    def download_by_filename(
        self, file_path: str, destination_file_name: str
    ) -> Optional[bytes]:
        blob = self._bucket.blob(file_path)
        if not blob.exists():
            # TODO: what should happen if a file doesnt exist?
            return None
        return blob.download_to_filename(destination_file_name)

    def delete_file(self, file_path: str) -> None:
        blob = self._bucket.blob(file_path)
        if not blob.exists():
            # TODO: what should happen if a file doesnt exist?
            return None
        blob.delete()

    def delete_files_from_directory(self, directory_path: str) -> None:
        blobs = self._list_files(directory_path)
        if len(blobs) == 0:
            # TODO: what should happen if the directory is empty?
            return None
        self._bucket.delete_blobs(blobs)

    def get_project_id(self) -> str:
        try:
            return self._client.project
        except Exception as e:
            print(f"Error retrieving project ID: {e}")
            return None

    def get_file_bytes(self, file_path: str) -> Optional[bytes]:
        blob = self._bucket.blob(file_path)
        if not blob.exists():
            # TODO: what should happen if file does not exist?
            return None
        file_bytes = blob.download_as_bytes()
        return file_bytes

    def upload_data(
        self, file_path: str, data: Union[BinaryIO, Dict], return_uri: bool = True
    ) -> None:
        """Uploads data to a GCS bucket.

        Args:
            file_path: The path within the bucket to store the file.
            data: The data to be uploaded.
        """

        # Create a blob in the bucket
        blob = self._bucket.blob(file_path)

        # Extract the file name from the file path
        file_name = os.path.basename(file_path)

        # Infer the data format from the file extension
        data_format = mimetypes.guess_type(file_name)[0]

        if isinstance(data, dict):
            # If data is a dictionary, convert it to a JSON string
            data = json.dumps(data)

        # Upload data as a string
        blob.upload_from_string(data, content_type=data_format)

        if return_uri:
            return f"gs://{blob.bucket.name}/{blob.name}"

    def upload_bytes(
        self, file_path: str, data: bytes, content_type: str = None, return_uri: bool = True
    ) -> Optional[str]:
        """Uploads bytes data to a GCS bucket.

        Args:
            file_path: The path within the bucket to store the file.
            data: The bytes data to be uploaded.
            content_type: The content type of the file.
            return_uri: Whether to return the GCS URI.

        Returns:
            GCS URI if return_uri is True, None otherwise.
        """
        try:
            # Create a blob in the bucket
            blob = self._bucket.blob(file_path)

            # Upload bytes data
            blob.upload_from_string(data, content_type=content_type)

            if return_uri:
                return f"gs://{blob.bucket.name}/{blob.name}"
            return None

        except Exception as e:
            print(f"Error uploading bytes to {file_path}: {e}")
            return None


# from google.cloud import storage
# from typing import List

# class GoogleCloudStorageClass:
#     def __init__(self, bucket_name: str):
#         self.client = storage.Client()
#         self.bucket = self.client.bucket(bucket_name)

#     def write_file(self, directory: str, file_name: str, data: bytes):
#         """
#         Uploads a file to a specified directory within the bucket.

#         :param directory: The directory within the bucket.
#         :param file_name: The name of the file to be uploaded.
#         :param data: The data to be uploaded.
#         """
#         blob = self.bucket.blob(f"{directory}/{file_name}")
#         blob.upload_from_string(data)
#         print(f"File {file_name} uploaded to {directory}.")

#     def read_file(self, directory: str, file_name: str) -> bytes:
#         """
#         Downloads a file from a specified directory within the bucket.

#         :param directory: The directory within the bucket.
#         :param file_name: The name of the file to be downloaded.
#         :return: The data of the downloaded file.
#         """
#         blob = self.bucket.blob(f"{directory}/{file_name}")
#         data = blob.download_as_bytes()
#         print(f"File {file_name} downloaded from {directory}.")
#         return data

#     def list_files(self, directory: str) -> List[str]:
#         """
#         Lists all files in a specified directory within the bucket.

#         :param directory: The directory within the bucket.
#         :return: A list of file names in the directory.
#         """
#         blobs = self.client.list_blobs(self.bucket, prefix=directory)
#         file_names = [blob.name for blob in blobs if not blob.name.endswith('/')]
#         print(f"Files in directory {directory}: {file_names}")
#         return file_names

#     def move_file(self, src_directory: str, src_file_name: str, dest_bucket_name: str, dest_directory: str):
#         """
#         Moves a file from one bucket to another.

#         :param src_directory: The source directory within the source bucket.
#         :param src_file_name: The name of the file to be moved.
#         :param dest_bucket_name: The name of the destination bucket.
#         :param dest_directory: The destination directory within the destination bucket.
#         """
#         if src_directory:
#             src_blob = self.bucket.blob(f"{src_directory}/{src_file_name}")
#         else:
#             src_blob = self.bucket.blob(f"{src_file_name}")

#         dest_bucket = self.client.bucket(dest_bucket_name)
#         if dest_directory:
#             dest_blob = dest_bucket.blob(f"{dest_directory}/{src_file_name}")
#         else:
#             dest_blob = dest_bucket.blob(f"{src_file_name}")

#         # Copy the blob to the new bucket
#         self.bucket.copy_blob(src_blob, dest_bucket, dest_blob.name)
#         print(f"File {src_file_name} copied to {dest_directory} in bucket {dest_bucket_name}.")

#         # Delete the original blob
#         src_blob.delete()
#         print(f"File {src_file_name} deleted from {src_directory} in bucket {self.bucket.name}.")
