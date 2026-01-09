import json
import time
import traceback
from functools import wraps

from config import get_settings
from fastapi import APIRouter, status
from logging_config import log_default, log_error
from models import (
    SplitterChildMetadata,
    DocAISplitterRequest,
    SplitDocumentRequest,
    SplitDocumentResponse,
)
from routes.docai_splitter import _perform_split_document
from services import FirestoreClass, GCSFileManager
from utils import (
    calculate_checksum_from_bytes,
    check_duplicates,
    check_firestore_for_duplicates,
    create_firestore_entries,
    generate_and_upload_child_pdfs,
    get_path_and_file_name,
    parse_gcs_uri,
    remove_file_extension,
)

settings = get_settings()

router = APIRouter()


def retry_with_exponential_backoff(max_retries: int = 3, base_delay: float = 1.0):
    """
    Decorator that implements exponential backoff retry mechanism for functions.
    
    Args:
        max_retries (int): Maximum number of retry attempts
        base_delay (float): Base delay in seconds between retries
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if attempt == max_retries:
                        # Log final failure
                        log_error(
                            function_name=f"{func.__name__}_retry",
                            endpoint="split_document",
                            log_message=f"Function failed after {max_retries} retries: {str(e)}",
                            error_type=type(e).__name__,
                            stack_trace=traceback.format_exc(),
                        )
                        raise
                    
                    # Calculate delay with exponential backoff
                    delay = base_delay * (2 ** attempt)
                    
                    # Log retry attempt
                    log_default(
                        log_message=f"Retry attempt {attempt + 1}/{max_retries} for {func.__name__}",
                        json_payload=json.dumps({
                            "attempt": attempt + 1,
                            "max_retries": max_retries,
                            "delay_seconds": delay,
                            "error": str(e),
                            "error_type": type(e).__name__,
                            "firestore_id": kwargs.get("firestore_id", "unknown")
                        }),
                    )
                    
                    time.sleep(delay)
            
            return None
        return wrapper
    return decorator


@router.post(
    path="/split_document",
    status_code=status.HTTP_200_OK,
)
def split_document_route(split_document_request: SplitDocumentRequest):

    # Extract metadata from request
    firestore_id = split_document_request.firestore_id
    gcs_uri = split_document_request.gcs_uri
    num_pages = split_document_request.num_pages
    retry = split_document_request.retry

    try:

        log_default(
            log_message="Splitter Processor Triggered",
            json_payload=json.dumps({"firestore_id": firestore_id}),
        )

        # For testing purposes
        if "failure_split_document" in gcs_uri:
            raise Exception("Test failure in split_document endpoint")

        # Initialize Firestore client
        firestore_client = FirestoreClass(
            database=settings.FIRESTORE_DATABASE,
            project_id=settings.PROJECT_ID,
        )

        # validate required fields are present
        if not gcs_uri:
            log_error(
                log_message="GCS URI not provided",
                error_type="HTTPException",
                json_payload=json.dumps({"firestore_id": firestore_id}),
            )
            return {
                "status": "failed",
                "log_message": "GCS URI not provided",
                "error_type": "GCS URI not provided",
                "stack_trace": None,
                "firestore_id": firestore_id,
            }

        # Read the PDF file bytes
        bucket, file_path = parse_gcs_uri(gcs_uri)
        gcs_client = GCSFileManager(bucket=bucket)
        pdf_bytes = gcs_client.get_file_bytes(file_path)

        # Calculate the checksum
        parent_checksum = calculate_checksum_from_bytes(pdf_bytes)

        # Check if the document is a duplicate
        parent_is_duplicate = check_firestore_for_duplicates(
            checksum=parent_checksum, firestore_instance=firestore_client
        )

        # Determine which processor to use based on file type
        # Check if this is an Excel-converted document
        is_excel_converted = False
        try:
            parent_doc = firestore_client.get_document(
                firestore_id,settings.FIRESTORE_PARENT_COLLECTION
            )
            is_excel_converted = parent_doc.get("file_type") == "excel_converted"
        except Exception as e:
            # If we can't determine file type, default to regular processor
            log_default(
                log_message="Could not determine file type, using default splitter processor",
                json_payload=json.dumps({"error": str(e), "firestore_id": firestore_id}),
            )
        
        # Use standard splitter processor for all documents (including Excel-converted)
        processor_id = settings.SPLITTER_PROCESSOR_ID
        processor_version_id = settings.SPLITTER_PROCESSOR_VERSION_ID
        log_default(
            log_message="Using standard splitter processor",
            json_payload=json.dumps({
                "firestore_id": firestore_id,
                "processor_id": processor_id,
                "file_type": "excel_converted" if is_excel_converted else "standard"
            }),
        )
        
        # make prediction
        request_payload = {
            "gcs_uri": gcs_uri,
            "project_id": settings.DOCAI_PROJECT_ID,
            "processor_model_id": processor_id,
            "processor_model_version_id": processor_version_id,
        }
        if num_pages >= 15:
            request_payload["batch"] = True
        else:
            request_payload["batch"] = False

        # Create request object
        request_object = DocAISplitterRequest(**request_payload)

        # Perform document split with retry mechanism and enhanced logging
        @retry_with_exponential_backoff(max_retries=3, base_delay=1.0)
        def perform_split_with_logging(docai_splitter_request, firestore_id):
            """Internal function to perform split with enhanced logging"""
            # Log the request details for debugging
            log_default(
                log_message="Starting document split operation",
                json_payload=json.dumps({
                    "firestore_id": firestore_id,
                    "gcs_uri": docai_splitter_request.gcs_uri,
                    "processor_id": docai_splitter_request.processor_model_id,
                    "processor_version": docai_splitter_request.processor_model_version_id,
                    "batch_processing": docai_splitter_request.batch
                }),
            )
            
            # Perform the actual document split
            response = _perform_split_document(docai_splitter_request=docai_splitter_request)
            
            # Enhanced logging: Log the type and basic info about the response
            response_type = type(response).__name__
            log_default(
                log_message=f"Document split operation returned response of type: {response_type}",
                json_payload=json.dumps({
                    "firestore_id": firestore_id,
                    "response_type": response_type,
                    "is_dict": isinstance(response, dict),
                    "is_pydantic_model": hasattr(response, 'model_dump')
                }),
            )
            
            # Check if response is an error dict
            if isinstance(response, dict):
                log_error(
                    function_name="perform_split_with_logging",
                    endpoint="split_document", 
                    log_message="Document split returned error response",
                    error_type="DocumentSplitError",
                    stack_trace=json.dumps({
                        "firestore_id": firestore_id,
                        "error_response": response
                    }),
                )
                return response
            
            # Success case: Log document info list details before model_dump
            if hasattr(response, 'documents') and response.documents:
                document_info_details = []
                for i, doc in enumerate(response.documents):
                    doc_details = {
                        "document_index": i,
                        "gcs_uri": getattr(doc, 'gcs_uri', 'N/A'),
                        "children_count": len(getattr(doc, 'children', [])),
                        "has_document_dict": hasattr(doc, 'document_dict') and doc.document_dict is not None
                    }
                    document_info_details.append(doc_details)
                
                log_default(
                    log_message="Document info list details before model_dump",
                    json_payload=json.dumps({
                        "firestore_id": firestore_id,
                        "total_documents": len(response.documents),
                        "document_details": document_info_details
                    }),
                )
            
            # Attempt model_dump with additional error handling
            try:
                response_dict = response.model_dump()
                log_default(
                    log_message="Successfully converted response to dict via model_dump",
                    json_payload=json.dumps({
                        "firestore_id": firestore_id,
                        "documents_count": len(response_dict.get("documents", []))
                    }),
                )
                return response_dict
                
            except Exception as model_dump_error:
                # Log specific model_dump failure details
                log_error(
                    function_name="perform_split_with_logging",
                    endpoint="split_document",
                    log_message=f"model_dump() failed on response: {str(model_dump_error)}",
                    error_type="ModelDumpError",
                    stack_trace=json.dumps({
                        "firestore_id": firestore_id,
                        "model_dump_error": str(model_dump_error),
                        "response_type": type(response).__name__,
                        "response_attributes": [attr for attr in dir(response) if not attr.startswith('_')],
                        "has_model_dump": hasattr(response, 'model_dump'),
                        "response_str": str(response)[:500]  # First 500 chars to avoid huge logs
                    }),
                )
                raise model_dump_error

        # Call the enhanced function with retry logic
        response = perform_split_with_logging(
            docai_splitter_request=request_object,
            firestore_id=firestore_id
        )

        # Check if we got an error response
        if isinstance(response, dict) and response.get("status") == "failed":
            log_error(
                function_name="split_document_route",
                endpoint="split_document",
                log_message="Document split operation failed",
                error_type="DocumentSplitFailure",
                stack_trace=json.dumps({
                    "firestore_id": firestore_id,
                    "error_response": response
                }),
            )
            return response

        # Ensure only one document is returned
        assert len(response["documents"]) == 1, "Expected only one document"

        # Extract document metadata
        document = response["documents"][0]
        bucket, file_path = parse_gcs_uri(document["gcs_uri"])
        file_path_no_file, file_name = get_path_and_file_name(file_path)
        document_dict = document["document_dict"]

        # Generate parent ID from file name
        parent_id = remove_file_extension(file_name)

        # Initialize GCS client
        gcs_client = GCSFileManager(bucket=settings.GCS_PROCESSING_BUCKET)

        # Upload document metadata alongside the parent file
        gcs_client.upload_data(
            file_path=f"{file_path_no_file}/splitter.json",
            data=document_dict,
        )

        # Log the number of splits found in the document
        log_default(
            log_message=f"Found {len(document_dict['entities'])} splits in document",
            json_payload=json.dumps({"firestore_id": firestore_id}),
        )

        # Generate and upload split PDFs
        document["children"] = generate_and_upload_child_pdfs(
            children=document["children"],
            parent_id=parent_id,
            parent_gcs_uri=gcs_uri,
            gcs_client=gcs_client,
            target_path=f"{firestore_id}/children",
        )

        # Check for duplicate entries
        document["children"] = check_duplicates(
            document["children"], firestore_instance=firestore_client, retry=retry
        )

        # Create Firestore entries for the split documents
        document["children"] = create_firestore_entries(
            document["children"],
            parent_firestore_id=firestore_id,
            firestore_instance=firestore_client,
        )

        child_documents = [
            SplitterChildMetadata(
                split=child["split"],
                firestore_id=child["firestore_id"],
                duplicate=child["duplicate"],
                split_gcs_uri=child["split_uri"],
                pdf_gcs_uri=child["pdf_uri"],
            )
            for child in document["children"]
        ]

        response_payload = SplitDocumentResponse(
            status="success",
            firestore_id=firestore_id,
            parent_gcs_uri=gcs_uri,
            num_pages=num_pages,
            duplicate=parent_is_duplicate,
            children=child_documents,
        )

        log_default(
            log_message="Document splitting successful",
            json_payload=response_payload.json(),
        )

        return response_payload

    except Exception as e:
        stack_trace = traceback.format_exc()
        log_error(
            function_name="split_document_route",
            endpoint="split_document",
            log_message=str(e),
            error_type=type(e).__name__,
            stack_trace=f"{firestore_id}: {stack_trace}",
        )
        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
            "firestore_id": firestore_id,
        }
