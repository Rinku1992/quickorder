"""
Enhanced PO failure alert with FBM number fallback logic.
Ensures we always get a meaningful document identifier, even for early failures.
"""

from datetime import datetime
from typing import Dict, Any

from config import get_settings
from services import BigQueryManager, FirestoreClass
from utils import get_secret, send_email
from utils.common import remove_file_extension
from logging_config import log_default, log_error

settings = get_settings()


def is_purchase_order(firestore_id: str) -> bool:
    """
    Check if the failed document is a Purchase Order.
    For early failures, check filename. For later failures, check child documents.
    """
    try:
        firestore_client = FirestoreClass(
            database=settings.FIRESTORE_DATABASE, 
            project_id=settings.PROJECT_ID
        )
        
        # First check if there are any child documents (later stage failure)
        filters = {
            "parent_firestore_id": [{"operator": "==", "value": firestore_id}]
        }
        child_docs = firestore_client.get_filtered_collection(
            collection=settings.FIRESTORE_CHILD_COLLECTION,
            filters=filters
        )
        
        # If child documents exist, check their document_type
        if child_docs:
            for child_doc in child_docs:
                if child_doc.get("document_type") == "Purchase_Order":
                    return True
            return False
        
        # No child documents - this is an early failure
        # Check parent document filename to determine if it's a PO
        parent_doc = firestore_client.get_document(
            firestore_id,
            settings.FIRESTORE_PARENT_COLLECTION
        )
        
        if parent_doc and parent_doc.get('file_name'):
            file_name = parent_doc.get('file_name', '').lower()
            # Assume files with FBM numbers or PO-like names are Purchase Orders
            if ('fbm-' in file_name or 
                'po-' in file_name or 
                'purchase' in file_name or 
                'order' in file_name or
                file_name.endswith('.zip') or    # Most uploads are PO ZIP files
                file_name.endswith('.xls') or    # Old Excel format (unsupported but clearly PO intent)
                file_name.endswith('.xlsx') or   # Modern Excel format
                file_name.endswith('.pdf') or    # PDF purchase orders
                file_name.endswith('.docx')):    # Word purchase orders
                return True
        
        # If we can't determine from filename, assume it's a PO to be safe
        return True
        
    except Exception as e:
        log_error(
            function_name="is_purchase_order",
            log_message=f"Failed to check document type: {str(e)}",
            error_type=type(e).__name__
        )
        # If we can't determine, assume it's a PO to be safe (don't miss alerts)
        return True


def get_po_details(firestore_id: str) -> Dict[str, str]:
    """
    Get PO details with multiple fallback sources for better identification.
    Priority: BigQuery header -> Firestore filename -> Firestore ID
    """
    try:
        # ATTEMPT 1: Try BigQuery header table (if processing got that far)
        try:
            bq_client = BigQueryManager(dataset_id=settings.BIGQUERY_DATASET)
            query = f"""
                SELECT h.myfbm_number, h.customer_name, h.customer_po
                FROM `{settings.PROJECT_ID}.{settings.BIGQUERY_DATASET}.{settings.HEADER_TABLE}` h
                WHERE h.parent_firestore_id = '{firestore_id}'
                LIMIT 1
            """
            
            results = bq_client.query_table(query)
            
            if results:
                row = dict(results[0])
                return {
                    'myfbm_number': row.get('myfbm_number', 'Unknown'),
                    'customer_name': row.get('customer_name', 'Unknown'),
                    'customer_po': row.get('customer_po', 'Unknown')
                }
        except Exception as bq_error:
            log_default(
                log_message=f"BigQuery lookup failed (expected for early failures): {str(bq_error)}",
                json_payload=f'{{"firestore_id": "{firestore_id}", "step": "bigquery_attempt"}}'
            )
        
        # ATTEMPT 2: Get FBM number from Firestore parent document filename
        try:
            log_default(
                log_message=f"Attempting Firestore lookup with collection: {settings.FIRESTORE_PARENT_COLLECTION}",
                json_payload=f'{{"firestore_id": "{firestore_id}", "collection": "{settings.FIRESTORE_PARENT_COLLECTION}"}}'
            )
            firestore_client = FirestoreClass(
                database=settings.FIRESTORE_DATABASE, 
                project_id=settings.PROJECT_ID
            )
            parent_doc = firestore_client.get_document(
                firestore_id,
                settings.FIRESTORE_PARENT_COLLECTION
            )
            
            if parent_doc and parent_doc.get('file_name'):
                file_name = parent_doc.get('file_name', '')
                fbm_number = remove_file_extension(file_name)
                log_default(
                    log_message=f"Using filename for FBM number: {fbm_number}",
                    json_payload=f'{{"firestore_id": "{firestore_id}", "fbm_number": "{fbm_number}"}}'
                )
                return {
                    'myfbm_number': fbm_number,
                    'customer_name': 'Unknown - Early Processing Failure',
                    'customer_po': 'Unknown - Early Processing Failure'
                }
        except Exception as firestore_error:
            log_default(
                log_message=f"Firestore lookup failed: {str(firestore_error)}",
                json_payload=f'{{"firestore_id": "{firestore_id}", "step": "firestore_attempt"}}'
            )
        
        # ATTEMPT 3: Use firestore_id as last resort identifier
        fallback_id = f'ID-{firestore_id[:8]}'
        log_default(
            log_message=f"Using firestore ID fallback: {fallback_id}",
            json_payload=f'{{"firestore_id": "{firestore_id}", "fallback_id": "{fallback_id}"}}'
        )
        return {
            'myfbm_number': fallback_id,
            'customer_name': 'Unknown - Processing Failed Early',
            'customer_po': 'Unknown - Processing Failed Early'
        }
            
    except Exception as e:
        # This should now rarely happen since we've handled individual exceptions above
        log_error(
            function_name="get_po_details",
            log_message=f"Unexpected error in get_po_details: {str(e)}",
            error_type=type(e).__name__
        )
        # Still use ID format instead of ERROR format
        fallback_id = f'ID-{firestore_id[:8]}'
        return {
            'myfbm_number': fallback_id,
            'customer_name': 'Error retrieving details',
            'customer_po': 'Error retrieving details'
        }


def send_simple_alert(firestore_id: str, error_details: Dict[str, Any], failure_point: str):
    """
    Send simple email alert when PO fails.
    Only sends alerts for documents that contain Purchase Orders.
    """
    try:
        # First check if this document contains any POs
        if not is_purchase_order(firestore_id):
            log_default(
                log_message=f"Skipping alert for non-PO document: {firestore_id}",
                json_payload=f'{{"firestore_id": "{firestore_id}", "reason": "not_purchase_order"}}'
            )
            return
        
        # Get PO details with fallback logic
        po_details = get_po_details(firestore_id)
        myfbm_number = po_details['myfbm_number']
        customer_name = po_details['customer_name']
        customer_po = po_details['customer_po']
        
        log_default(
            log_message=f"Sending PO failure alert for: {myfbm_number}",
            json_payload=f'{{"firestore_id": "{firestore_id}", "myfbm_number": "{myfbm_number}", "failure_point": "{failure_point}"}}'
        )
        
        # Extract error info
        error_type = error_details.get("error_type", "Unknown")
        log_message = error_details.get("log_message", "No details")
        
        # Use ALERT_EMAIL for both environments (values differ per env file)
        
        alert_email = settings.ALERT_EMAIL
        
        # Email subject and body with meaningful FBM number
        subject = f"Exception on Order {myfbm_number}"
        body = f"""The Quick Order processing pipeline has encountered an error in handling order {myfbm_number}. Please raise this to the development team and they will inform whether a retry or bugfix is needed.

Additional Details:
Customer: {customer_name}
Customer PO: {customer_po}
Order ID: {firestore_id}
Error: {error_type}
Failed at: {failure_point}
Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Error Details: {log_message}"""
        
        # Send email
        mailgun_user = get_secret("MAILGUN_USER")
        mailgun_password = get_secret("MAILGUN_PASSWORD")
        
        result = send_email(
            to_email=alert_email,
            subject=subject,
            body=body,
            mailgun_user=mailgun_user,
            mailgun_password=mailgun_password
        )
        
        # Log result
        if result.get("success"):
            log_default(
                log_message=f"Alert sent for {myfbm_number} ({firestore_id})",
                json_payload=f'{{"myfbm_number": "{myfbm_number}", "customer_name": "{customer_name}", "firestore_id": "{firestore_id}"}}'
            )
        else:
            log_error(
                function_name="send_simple_alert",
                log_message=f"Alert failed for {myfbm_number}: {result.get('message')}",
                error_type="AlertFailure"
            )
            
    except Exception as e:
        log_error(
            function_name="send_simple_alert",
            log_message=f"Alert error: {str(e)}",
            error_type=type(e).__name__
        )