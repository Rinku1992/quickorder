import json
import logging
import re
import traceback
from typing import Dict, List, Optional, Union

from config import get_settings
from google.api_core import exceptions as core_exceptions
from google.api_core import retry as retries
from google.api_core.client_options import ClientOptions
from google.api_core.exceptions import InternalServerError, RetryError
from google.cloud import documentai_v1beta3 as documentai
from google.cloud import storage
from google.cloud.documentai_toolbox import gcs_utilities
from logging_config import log_default
from services import GCSFileManager
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential
from utils import parse_gcs_uri
from functools import lru_cache

logging.basicConfig(level=logging.INFO)

settings = get_settings()


@lru_cache
def get_docai_processor_client(
    location: str,
) -> documentai.DocumentProcessorServiceClient:
    """
    Function to get the Document AI Processor Service client object if it's cached and creates a new client if not
    """
    return documentai.DocumentProcessorServiceClient(
        client_options=ClientOptions(
            api_endpoint=f"{location}-documentai.googleapis.com"
        )
    )


@lru_cache
def get_docai_service_client(location: str) -> documentai.DocumentServiceClient:
    """
    Function to get the Document AI Document Service client object if it's cached and creates a new client if not
    """
    return documentai.DocumentServiceClient(
        client_options=ClientOptions(
            api_endpoint=f"{location}-documentai.googleapis.com"
        )
    )


class DocAIMetadataClient:
    def __init__(
        self,
        project_id: str,
        location: str = "us",
        normalized_fields: list = settings.NORMALIZED_FIELDS,
    ):
        self.project_id = project_id
        self.location = location
        self.client = documentai.DocumentProcessorServiceClient(
            client_options=ClientOptions(
                api_endpoint=f"{location}-documentai.googleapis.com"
            )
        )
        self.service_client = get_docai_service_client(location)
        self.normalized_fields = normalized_fields

    def list_processors(
        self, return_json: bool = False
    ) -> List[Union[Dict, documentai.Processor]]:
        parent = self.client.common_location_path(self.project_id, self.location)

        if return_json:
            return [
                documentai.Processor.to_dict(processor)
                for processor in self.client.list_processors(parent=parent)
            ]

        return self.client.list_processors(parent=parent)

    def extract_batch_document_objects(
        self, metadata_list: list[documentai.BatchProcessMetadata]
    ) -> List[Dict]:

        storage_client = storage.Client()

        document_result_list = []

        for metadata in metadata_list:
            print("Output files:")
            # One process per Input Document
            for process in list(metadata.individual_process_statuses):
                # output_gcs_destination format: gs://BUCKET/PREFIX/OPERATION_NUMBER/INPUT_FILE_NUMBER/
                # The Cloud Storage API requires the bucket name and URI prefix separately
                matches = re.match(r"gs://(.*?)/(.*)", process.output_gcs_destination)
                if not matches:
                    print(
                        "Could not parse output GCS destination:",
                        process.output_gcs_destination,
                    )
                    continue

                output_bucket, output_prefix = matches.groups()

                # Get List of Document Objects from the Output Bucket
                output_blobs = storage_client.list_blobs(
                    output_bucket, prefix=output_prefix
                )

                # Document AI may output multiple JSON files per source file
                for blob in output_blobs:
                    # Document AI should only output JSON files to GCS
                    if blob.content_type != "application/json":
                        print(
                            f"Skipping non-supported file: {blob.name} - Mimetype: {blob.content_type}"
                        )
                        continue

                    # Download JSON File as bytes object and convert to Document Object
                    print(f"Fetching {blob.name}")
                    document = documentai.Document.from_json(
                        blob.download_as_bytes(), ignore_unknown_fields=True
                    )

                    document_result_list.append(
                        {
                            "pdf_uri": process.input_gcs_source,
                            "document_object": document.to_dict(),
                        }
                    )

                    # # For a full list of Document object attributes, please reference this page:
                    # # https://cloud.google.com/python/docs/reference/documentai/latest/google.cloud.documentai_v1.types.Document

                    # # Read the text recognition output from the processor
                    # print("The document contains the following text:")
                    # print(document.text)

        return document_result_list

    def parse_document_object(self, document_dict: dict) -> dict:

        try:

            return {
                "document_text": document_dict["text"],
                "document_entities": [
                    self._parse_entity(entity) for entity in document_dict["entities"]
                ],
            }

        except KeyError as e:
            raise ValueError(
                f"Document object does not contain required key(s): {e.args[0]}"
            )

    def parsed_normalized_date(self, normalized_value: dict) -> str:
        logging.info("normalized_value: %s", normalized_value)
        if normalized_value:
            return normalized_value["text"]
        else:
            return None

    def _parse_entity(self, entity: dict) -> dict:
        text_anchor = entity.get("textAnchor") or entity.get("text_anchor")
        content = text_anchor.get("content") if text_anchor else None

        parsed_entity = {
            "id": entity["id"],
            "content": (
                self.parsed_normalized_date(
                    entity.get("normalizedValue") or entity.get("normalized_value")
                )
                if entity.get("type") or entity.get("type_") in self.normalized_fields
                else entity.get("mentionText") or entity.get("mention_text")
            ),
            "mention_text": entity.get("mentionText") or entity.get("mention_text"),
            "type_": entity.get("type") or entity.get("type_"),
            "confidence": entity["confidence"],
            "coordinates": (
                entity.get("page_anchor", {})
                .get("page_refs", [{}])[0]
                .get("bounding_poly", {})
                .get("normalized_vertices", [])
                if entity.get("properties") == []
                and entity.get("page_anchor", {}).get("page_refs")
                else []
            ),
            "page_number": (
                entity.get("page_anchor", {}).get("page_refs", [{}])[0].get("page")
                if entity.get("properties") == []
                else None
            ),
        }

        if "properties" in entity:
            parsed_entity["properties"] = [
                self._parse_entity(prop) for prop in entity["properties"]
            ]

        return parsed_entity

    def find_entity(self, parsed_document_object, entity_type) -> Optional[dict]:

        for extraction in parsed_document_object:

            if extraction["type_"] == entity_type:
                return extraction["mention_text"]
            if extraction.get("properties"):
                for prop in extraction["properties"]:
                    if prop["type_"] == entity_type:
                        return prop["mention_text"]
        return None

    def add_entity_label_to_doc_obj(
        self,
        document_obj_entities: list,
        entity_name: str,
        entity_value: str,
        confidence: str = "LLM Extraction",
    ):
        """
        Adds a new field label and value to the document object in the same structure as existing entries.

        Args:
            document (list): List of dictionaries representing the document.
            field_name (str): The name of the field to add.
            field_value (str): The value of the field to add.
            confidence (str): The confidence level of the new field.

        Returns:
            list: Updated document object with the new field added.
        """
        # Generate a new ID by incrementing the highest existing ID
        try:
            new_id = str(max(int(item["id"]) for item in document_obj_entities) + 1)
        except ValueError:
            raise ValueError(
                f"No existing entities found in the document. {document_obj_entities}"
            )

        # Create the new entry
        new_entry = {
            "id": new_id,
            "content": entity_value,
            "mention_text": entity_value,
            "type_": entity_name,
            "confidence": confidence,  # Assign a default confidence value of 1.0
            "properties": [],  # Default to an empty properties list
        }

        # Append the new entry to the document
        document_obj_entities.append(new_entry)

        return document_obj_entities

    def append_entity_to_line_item(
        self,
        document_obj_entities: list,
        line_item_id: int,
        entity_name: str,
        entity_value: str,
        confidence: str,
    ):

        for entity in document_obj_entities:
            if entity["id"] == line_item_id:
                new_id = str(max(int(item["id"]) for item in entity["properties"]) + 1)
                new_entry = {
                    "id": new_id,
                    "content": entity_value,
                    "mention_text": entity_value,
                    "type_": entity_name,
                    "confidence": confidence,
                }
                entity["properties"].append(new_entry)
                return document_obj_entities

        return document_obj_entities

    def update_entity_label_in_doc_obj(
        self,
        document_obj_entities: list,
        entity_name: str,
        entity_value: str,
        entity_id: str = None,
        confidence: str = "LLM Refactor",
    ):
        """
        Updates an existing label in the document list based on the field name and entity_id.

        Args:
            document (list): List of dictionaries representing the document.
            field_name (str): The name of the field to update.
            entity_id (str): The ID of the specific entity to update.
            new_value (str): The new value for the specified label.
            confidence (str): The confidence level of the updated value.

        Returns:
            list: Updated document list with the specified label updated.
        """
        for item in document_obj_entities:
            if entity_id:  # If an entity ID is provided, update the entity with that ID
                if item["type_"] == entity_name and item["id"] == entity_id:
                    item["content"] = entity_value
                    item["mention_text"] = entity_value
                    item["confidence"] = confidence
                    return document_obj_entities
            else:
                if item["type_"] == entity_name:
                    item["content"] = entity_value
                    item["mention_text"] = entity_value
                    item["confidence"] = confidence
                    return document_obj_entities

        # If no match is found, raise an exception or return the original document
        raise ValueError(
            f"No matching entity found for text_type '{entity_name}' with id '{entity_id}'."
        )

    def update_and_append_to_doc_obj(
        self,
        project_id: str,
        doc_obj: dict,
        new_field_values: List[Dict[str, str]],
    ):

        docai_client = DocAIMetadataClient(project_id=project_id)

        for field, value in new_field_values.items():
            # Case 1: Append a new field - identify this as the use case by seeing if field exists in document object yet
            if docai_client.find_entity(doc_obj, entity_type=field) is None:
                doc_obj = docai_client.add_entity_label_to_doc_obj(
                    doc_obj, field, value
                )
            # Case 2: Update an existing field - identify this as the use case by looping through outputs in
            else:
                doc_obj = docai_client.update_entity_label_in_doc_obj(
                    doc_obj, field, value
                )

        return doc_obj

    def identify_missing_fields(
        self, parsed_document_object, required_fields
    ) -> List[str]:
        missing_fields = []
        for r in required_fields:
            if not self.find_entity(parsed_document_object, r):
                missing_fields.append(r)
        return missing_fields


class DocumentAIClient(DocAIMetadataClient):
    def __init__(
        self,
        project_id: str,
        processor_id: str,
        location: str = "us",
        normalized_fields: Optional[List[str]] = [],
        required_fields: Optional[List[str]] = [],
    ):
        super().__init__(project_id=project_id, location=location)
        self.processor_id = processor_id
        self.normalized_fields = normalized_fields
        self.processor_details = self.get_processor_metadata(processor_id=processor_id)
        log_default(
            log_message="Processor Details",
            json_payload=str(self.processor_details),
        )
        self.required_processor_fields = required_fields

        # Adding this logging here to check test if the processor version ID is being set correctly
        import os
        import logging
        logger = logging.getLogger(__name__)
        processor_version_id = os.getenv("EXTRACTOR_PROCESSOR_VERSION_ID")
        logger.info(f"Using DocAI Processor: {self.processor_id}, Version: {processor_version_id}")

    def get_processor_metadata(self, processor_id: str = None) -> dict:
        processor_list = self.list_processors()

        for processor in processor_list:

            if processor.name.split("/")[-1] == processor_id:

                processor_metadata = {
                    "path": processor.name,
                    "id": processor.name.split("/")[-1],
                    "type_": processor.type_,
                    "display_name": processor.display_name,
                    "state": processor.state,
                    "process_endpoint": processor.process_endpoint,
                    "default_version": processor.default_processor_version,
                    "create_time": processor.create_time,
                }

                return processor_metadata

        raise Exception(f"Processor {processor_id} not found")

    def online_process_document_with_retries(self, request):
        """
        Processes a document with retries using the client.
        Handles transient errors and avoids retrying non-retryable errors.
        """
        # Define the retry strategy for the client
        retry = retries.Retry(
            initial=1.0,
            maximum=5.0,
            multiplier=9,
            predicate=retries.if_exception_type(
                core_exceptions.ServiceUnavailable,
                core_exceptions.TooManyRequests,
                core_exceptions.DeadlineExceeded,
            ),
        )

        try:
            # Process the document with retries
            result = self.client.process_document(
                request=request, timeout=500, retry=retry
            )
            return result

        except core_exceptions.InvalidArgument as e:
            # Handle non-retryable error: InvalidArgument
            raise ValueError(f"Invalid request: {e.message}")

        except Exception as e:
            # logger.error(f"Unexpected exception type: {type(e).__name__}, message: {str(e)}")
            raise e

    def batch_process_documents(
        self,
        gcs_output_uri: str,
        processor_version_id: Optional[str] = None,
        gcs_input_uri: Optional[str] = None,
        gcs_input_bucket: Optional[str] = None,
        gcs_input_prefix: Optional[str] = None,
        field_mask: Optional[str] = None,
        timeout: int = 400,
        batch_size: int = 50,
    ) -> List[Dict]:

        # Cloud Storage URI for the Output Directory
        gcs_output_config = documentai.DocumentOutputConfig.GcsOutputConfig(
            gcs_uri=gcs_output_uri, field_mask=field_mask
        )

        # Where to write results
        output_config = documentai.DocumentOutputConfig(
            gcs_output_config=gcs_output_config
        )

        if processor_version_id:
            # The full resource name of the processor version, e.g.:
            # projects/{project_id}/locations/{location}/processors/{processor_id}/processorVersions/{processor_version_id}
            name = self.client.processor_version_path(
                self.project_id,
                self.location,
                self.processor_details["id"],
                processor_version_id,
            )

        else:
            # The full resource name of the processor, e.g.:
            # projects/{project_id}/locations/{location}/processors/{processor_id}
            name = self.client.processor_path(
                self.project_id, self.location, self.processor_details["id"]
            )

        if gcs_input_uri:  # we have fully qualified gs://<bucket>/<path>
            bucket_name = gcs_input_uri.split("/")[2]
            gcs_prefix = gcs_input_uri.replace(f"gs://{bucket_name}/", "")

            batches = gcs_utilities.create_batches(
                gcs_bucket_name=bucket_name,
                gcs_prefix=gcs_prefix,
                batch_size=batch_size,
            )

        elif gcs_input_bucket and gcs_input_prefix:  # we have bucket and prefix
            batches = gcs_utilities.create_batches(
                gcs_bucket_name=gcs_input_bucket,
                gcs_prefix=gcs_input_prefix,
                batch_size=batch_size,
            )
        else:
            raise ValueError(
                "Invalid input. Please provide either gcs_input_uri or both gcs_input_bucket and gcs_input_prefix."
            )

        metadata_objects = []

        for batch in batches:
            print(f"{len(batch.gcs_documents.documents)} files in batch.")
            print(batch.gcs_documents.documents)

            request = documentai.BatchProcessRequest(
                name=name, input_documents=batch, document_output_config=output_config
            )

            # BatchProcess returns a Long Running Operation (LRO)
            operation = self.client.batch_process_documents(request)

            # Continually polls the operation until it is complete.
            # This could take some time for larger files
            # Format: projects/{project_id}/locations/{location}/operations/{operation_id}
            try:
                print(
                    f"Waiting for operation {operation.operation.name} to complete..."
                )
                operation.result(timeout=timeout)
            # Catch exception when operation doesn't finish before timeout
            except (RetryError, InternalServerError) as e:
                print(e.message)

            # NOTE: Can also use callbacks for asynchronous processing
            #
            # def my_callback(future):
            #   result = future.result()
            #
            # operation.add_done_callback(my_callback)

            # After the operation is complete,
            # get output document information from operation metadata
            metadata = documentai.BatchProcessMetadata(operation.metadata)

            if metadata.state != documentai.BatchProcessMetadata.State.SUCCEEDED:
                raise ValueError(f"Batch Process Failed: {metadata.state_message}")

            metadata_objects.append(metadata)

        return metadata_objects

    def online_process_document(
        self,
        processor_version_id: Optional[str] = None,
        gcs_uri: Optional[str] = None,
        bucket: Optional[str] = None,
        file_path: Optional[str] = None,
        mime_type: str = "application/pdf",
        pages: Optional[List[int]] = None,
        field_mask: Optional[str] = None,
        return_json: bool = True,
    ) -> Union[Dict, documentai.types.document.Document]:

        try:

            if (gcs_uri is None) == (bucket is None or file_path is None):
                raise ValueError(
                    "Either gcs_uri or both bucket and file_path must be provided, but not both"
                )

            if gcs_uri:
                bucket, file_path = parse_gcs_uri(gcs_uri)

            # Validate that the file_path is not a folder
            if file_path.endswith("/"):
                raise ValueError(
                    f"Provided file path '{file_path}' is a folder, not a file."
                )

            gcs_client = GCSFileManager(bucket=bucket)
            # image_content = gcs_client.get_file_bytes(file_path)
            try:
                image_content = gcs_client.get_file_bytes(file_path)
            except FileNotFoundError:
                raise ValueError(
                    f"The file '{file_path}' was not found in bucket '{bucket}'."
                )
            except Exception as e:
                raise RuntimeError(f"Error retrieving file: {e}")

            if processor_version_id:
                name = self.client.processor_version_path(
                    self.project_id,
                    self.location,
                    self.processor_details["id"],
                    processor_version_id,
                )
            else:
                name = self.processor_details["path"]

            raw_document = documentai.RawDocument(
                content=image_content, mime_type=mime_type
            )

            process_options = (
                documentai.ProcessOptions(
                    individual_page_selector=documentai.ProcessOptions.IndividualPageSelector(
                        pages=pages
                    )
                )
                if pages
                else None
            )

            request = documentai.ProcessRequest(
                name=name,
                raw_document=raw_document,
                field_mask=field_mask,
                process_options=process_options,
            )

            result = self.online_process_document_with_retries(request=request)

            if return_json:
                return documentai.types.document.Document.to_dict(result.document)

            return result.document

        except Exception as e:
            return {
                "status": "failed",
                "error": {
                    "message": str(e),
                    "type": type(e).__name__,
                    "stack_trace": traceback.format_exc(),
                },
            }

    def get_labeled_document_uris(self, split_type: str):
        """
        Gets all the document object IDs and GCS URIs for labeled documents in the processor's dataset.

        Args:
            split_type (str): The type of split to retrieve documents for, e.g., 'train' or 'test'.


        TODO: Currently this is designed to work with a user-defined dataset (i.e. a gcs location) but will not work with a google-managed location. Need to update to work with both.
        """

        # define the processor dataset path
        processor_dataset_id = f"{self.processor_details['path']}/dataset"

        # make request to get all documents in test set
        if split_type.lower() == "train":
            filter_value = (
                "SplitType=DATASET_SPLIT_TRAIN AND LabelingState=DOCUMENT_LABELED"
            )
        elif split_type.lower() == "test":
            filter_value = (
                "SplitType=DATASET_SPLIT_TEST AND LabelingState=DOCUMENT_LABELED"
            )
        else:
            raise ValueError("Invalid split type. Must be 'train' or 'test'.")

        listDocRequest = documentai.ListDocumentsRequest(
            dataset=processor_dataset_id, page_size=100, filter=filter_value
        )
        doc_list = self.service_client.list_documents(listDocRequest)

        # Get all document GCS uri and store in list for final return
        document_list = []
        for doc in doc_list.document_metadata:
            metadata_dict = documentai.DocumentMetadata.to_dict(doc)
            if "gcs_managed_doc_id" in metadata_dict["document_id"].keys():
                doc_id = metadata_dict["document_id"]["gcs_managed_doc_id"]["gcs_uri"]
            else:
                doc_id = metadata_dict["document_id"]["unmanaged_doc_id"]["doc_id"]

            document_list += [{"display_name": doc.display_name, "doc_id": doc_id}]

        while (
            str(doc_list.next_page_token) != ""
        ):  # this iterates through every 100 documents in the test set
            listDocRequest = documentai.ListDocumentsRequest(
                dataset=processor_dataset_id,
                page_size=100,
                filter=filter_value,
                page_token=doc_list.next_page_token,
            )
            doc_list = self.service_client.list_documents(listDocRequest)

            for doc in doc_list.document_metadata:
                metadata_dict = documentai.DocumentMetadata.to_dict(doc)
            if "gcs_managed_doc_id" in metadata_dict["document_id"].keys():
                doc_id = metadata_dict["document_id"]["gcs_managed_doc_id"]["gcs_uri"]
            else:
                doc_id = metadata_dict["document_id"]["unmanaged_doc_id"]["doc_id"]

            document_list += [{"display_name": doc.display_name, "doc_id": doc_id}]

        return document_list

    def get_document(
        self, gcs_managed_doc_id: str = None, unmanaged_doc_id: str = None
    ):

        # document_id_obj = documentai.types.DocumentId(
        #     gcs_managed_doc_id=documentai.types.DocumentId.GCSManagedDocumentId(
        #         gcs_uri=document_uri
        #     )
        # )

        if gcs_managed_doc_id:
            document_id = documentai.types.DocumentId(
                gcs_managed_doc_id=documentai.DocumentId.GCSManagedDocumentId(
                    gcs_uri=gcs_managed_doc_id
                )
            )
        elif unmanaged_doc_id:
            document_id = documentai.types.DocumentId(
                unmanaged_doc_id=documentai.types.DocumentId.UnmanagedDocumentId(
                    doc_id=unmanaged_doc_id
                )
            )
        else:
            raise "Must provide either the gcs_managed_doc_id or the unmanaged_doc_id"

        # get_doc_request = documentai.GetDocumentRequest(
        #     dataset = processor_dataset_id,
        #     document_id = document_id_obj
        # )

        request = documentai.GetDocumentRequest(
            dataset=f"{self.processor_details['path']}/dataset", document_id=document_id
        )

        document_object = self.service_client.get_document(request).document

        return documentai.types.document.Document.to_dict(document_object)
