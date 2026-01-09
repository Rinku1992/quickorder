import os
import hashlib
from io import BytesIO
from datetime import datetime, timezone
import json
import base64

from PyPDF2 import PdfReader
from PIL import Image
import pillow_heif
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.utils import ImageReader
from docx import Document
from io import BytesIO
from google.cloud import storage

from VariableConfig import (
    FIRESTORE_COLLECTION,
    HANDOFF_BUCKET,
    BIGQUERY_TABLE,
    WORKFLOW_INVOCATION_URL,
)

# Register HEIF opener with Pillow
pillow_heif.register_heif_opener()


def is_image_file(file_path):
    """Check if a file is a supported image format (HEIC, JPG, JPEG, or PNG)."""
    file_extension = file_path.lower().split('.')[-1]
    return file_extension in ['heic', 'jpg', 'jpeg', 'png']


def convert_image_to_pdf(image_bytes, original_filename):
    """
    Convert image bytes to PDF bytes.
    Supports HEIC, JPG, JPEG, and PNG formats.
    
    Args:
        image_bytes: Bytes of the image file
        original_filename: Original filename for error reporting
        
    Returns:
        PDF bytes
    """
    try:
        # Open the image using PIL
        image = Image.open(BytesIO(image_bytes))
        
        # Convert to RGB if necessary (HEIC files are sometimes in different color modes)
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        # Create PDF in memory
        pdf_buffer = BytesIO()
        
        # Get image dimensions
        img_width, img_height = image.size
        
        # Calculate appropriate page size (A4 or Letter based on aspect ratio)
        page_width, page_height = A4
        
        # Calculate scaling to fit image on page while maintaining aspect ratio
        scale_x = page_width / img_width
        scale_y = page_height / img_height
        scale = min(scale_x, scale_y)
        
        # Calculate centered position
        scaled_width = img_width * scale
        scaled_height = img_height * scale
        x_offset = (page_width - scaled_width) / 2
        y_offset = (page_height - scaled_height) / 2
        
        # Create PDF
        c = canvas.Canvas(pdf_buffer, pagesize=A4)
        
        # Use ImageReader to handle PIL Image for reportlab
        img_reader = ImageReader(image)
        c.drawImage(img_reader, x_offset, y_offset, width=scaled_width, height=scaled_height)
        c.save()
        
        # Get PDF bytes
        pdf_buffer.seek(0)
        pdf_bytes = pdf_buffer.read()
        
        print(f"Successfully converted {original_filename} to PDF")
        return pdf_bytes
        
    except Exception as e:
        print(f"Error converting {original_filename} to PDF: {str(e)}")
        raise Exception(f"Failed to convert image to PDF: {str(e)}")


def get_image_bytes_from_gcs(bucket_name, file_path):
    """Gets image bytes from GCS for any supported image format (HEIC, JPG, JPEG, PNG)."""
    
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(file_path)
    file_bytes = blob.download_as_bytes()
    print(f"Read {len(file_bytes)} bytes from image file {file_path}")
    return file_bytes


def get_number_of_pages(file_bytes):
    """Gets the number of pages in a PDF file from a byte string."""
    file_stream = BytesIO(file_bytes)
    reader = PdfReader(file_stream)
    return len(reader.pages)


def remove_file_extension(file_name):
    return os.path.splitext(file_name)[0]


def get_path_and_file_name(file_name):
    path = os.path.dirname(file_name)
    base_file_name = os.path.basename(file_name)
    return path, base_file_name


def calculate_checksum_from_bytes(file_bytes):
    """Calculates the checksum (SHA-256) of a byte string."""
    sha256_hash = hashlib.sha256()
    sha256_hash.update(file_bytes)
    return sha256_hash.hexdigest()


def create_big_query_object(
    firestore_id, num_pages, duplicate_override, gcs_file_uri, exception_type
):
    return {
        "exception_type": exception_type,
        "parent_firestore_id": firestore_id,
        "retry": duplicate_override,
        "parent_gcs_uri": gcs_file_uri,
        "num_pages": num_pages,
        "upload_timestamp": datetime.now(timezone.utc).isoformat(),
    }


def handle_exception(
    task_client,
    fs_class,
    big_query_client,
    gcs_file_uri,
    base_file_name,
    path,
    json_gcs_uri,
    bucket_name,
    create_time,
    num_of_pages,
    checksum,
    destination_folder,
    duplicate_override,
    exception_type,
    stack_trace=None,
    log_message=None,
):

    # format dict for firestore
    document_insert = {
        "file_checksum": checksum,
        "file_name": base_file_name,
        "file_path": path,
        "bucket": bucket_name,
        "ingestion_timestamp": create_time,
        "num_of_pages": num_of_pages,
        "status": "Failed",
        "retry": duplicate_override,
    }

    # create firestore document
    firestore_id = fs_class.create_document(
        FIRESTORE_COLLECTION, insert_dict=document_insert
    )

    # form gcs uri for big query
    formed_gcs_uri = f"gs://{HANDOFF_BUCKET}/{destination_folder}/{base_file_name}"

    # format dict for bigquery
    big_query_object = create_big_query_object(
        firestore_id,
        num_of_pages,
        duplicate_override,
        formed_gcs_uri,
        exception_type,
    )
    # insert record into big query
    big_query_client.insert_rows(BIGQUERY_TABLE, [big_query_object])

    message = {
        "status": "exception",
        "firestore_id": firestore_id,
        "num_of_pages": num_of_pages,
        "gcs_uri": gcs_file_uri,
        "file_name": base_file_name,
        "file_path": path,
        "json_gcs_uri": json_gcs_uri,
        "bucket": bucket_name,
        "file_checksum": checksum,
        "created_at": create_time,
        "ingestion_timestamp": create_time,
        "retry": duplicate_override,
        "error_type": exception_type,
        "stack_trace": stack_trace,
        "log_message": log_message,
    }

    message_json = json.dumps(message)
    message_base64 = base64.b64encode(message_json.encode("utf-8")).decode("utf-8")

    print(f"Handle Exception Message to Cloud Task Queue: {message_json}")

    task_client.create_task(
        url=WORKFLOW_INVOCATION_URL, payload={"data": message_base64}
    )

    # # move file to exception/duplicate folder
    # gcs_client.copy_file(
    #     source_gcs_uri=gcs_file_uri,
    #     destination_bucket_name=HANDOFF_BUCKET,
    #     destination_folder_name=destination_folder,
    # )
    # print("################################################")
    # print(f"Exception Type: {exception_type}")
    # print(f"Firestore ID: {firestore_id}")
    # print(f"Formed GCS URI: {formed_gcs_uri}")
    # print("################################################")

    # This line is for local testing
    return f"Exception type: {exception_type}", 400


def convert_docx_to_pdf(docx_bytes, original_filename):
    """
    Convert DOCX bytes to PDF bytes.
    
    Args:
        docx_bytes: Bytes of the DOCX file
        original_filename: Original filename for error reporting
        
    Returns:
        PDF bytes
    """
    try:
        print(f"Starting DOCX conversion of {original_filename}")
        print(f"DOCX bytes length: {len(docx_bytes) if docx_bytes else 'None'}")
        
        # Validate input bytes
        if not docx_bytes:
            raise ValueError(f"Empty or None DOCX bytes for {original_filename}")
        
        if len(docx_bytes) == 0:
            raise ValueError(f"Zero-length DOCX bytes for {original_filename}")
        
        if len(docx_bytes) < 100:
            raise ValueError(f"DOCX bytes too small for {original_filename}: {len(docx_bytes)} bytes")
        
        # Check if it's actually a DOCX file (should start with PK signature for ZIP)
        if not docx_bytes.startswith(b'PK'):
            raise ValueError(f"File does not appear to be a valid DOCX (missing PK signature): {original_filename}")
        
        print(f"Valid DOCX file detected for {original_filename}")
        
        # Load the DOCX document
        docx_stream = BytesIO(docx_bytes)
        doc = Document(docx_stream)
        
        print(f"DOCX loaded: {len(doc.paragraphs)} paragraphs, {len(doc.tables)} tables")
        
        # Create PDF using reportlab
        pdf_buffer = BytesIO()
        
        # Use A4 page size
        page_width, page_height = A4
        
        # Create PDF canvas
        c = canvas.Canvas(pdf_buffer, pagesize=A4)
        
        # Set font and size
        font_size = 12
        line_height = font_size * 1.2
        margin = 50
        
        y_position = page_height - margin
        
        # Process paragraphs
        for paragraph in doc.paragraphs:
            if y_position < margin + line_height:
                # Start new page
                c.showPage()
                y_position = page_height - margin
                c.setFont("Helvetica", font_size)
            
            # Handle paragraph text
            if paragraph.text.strip():
                # Check for heading styles
                if paragraph.style.name.startswith('Heading'):
                    c.setFont("Helvetica-Bold", font_size + 2)
                    y_position -= line_height * 1.5
                else:
                    c.setFont("Helvetica", font_size)
                    y_position -= line_height
                
                # Draw text
                c.drawString(margin, y_position, paragraph.text.strip())
        
        # Process tables
        for table in doc.tables:
            if y_position < margin + (len(table.rows) + 1) * line_height:
                # Start new page for table
                c.showPage()
                y_position = page_height - margin
                c.setFont("Helvetica", font_size)
            
            # Draw table
            table_y = y_position
            for i, row in enumerate(table.rows):
                if table_y < margin + line_height:
                    # Start new page
                    c.showPage()
                    table_y = page_height - margin
                    c.setFont("Helvetica", font_size)
                
                x_position = margin
                for cell in row.cells:
                    cell_text = cell.text.strip() if cell.text else ""
                    c.drawString(x_position, table_y, cell_text)
                    x_position += 100  # Fixed column width for simplicity
                
                table_y -= line_height
            
            y_position = table_y - line_height
        
        # Save PDF
        c.save()
        
        # Get PDF bytes
        pdf_buffer.seek(0)
        pdf_bytes = pdf_buffer.read()
        
        print(f"Successfully converted {original_filename} to PDF ({len(pdf_bytes)} bytes)")
        return pdf_bytes
        
    except Exception as e:
        error_msg = f"Error converting {original_filename} to PDF: {type(e).__name__}: {str(e)}"
        print(error_msg)
        
        # Additional debugging for DOCX files
        if original_filename.lower().endswith('.docx'):
            print(f"DOCX-specific debugging:")
            print(f"  - Bytes length: {len(docx_bytes) if docx_bytes else 'None'}")
            print(f"  - Bytes type: {type(docx_bytes)}")
            print(f"  - First 100 bytes: {docx_bytes[:100] if docx_bytes and len(docx_bytes) >= 100 else 'N/A'}")
        
        raise Exception(error_msg)


def is_docx_file(file_path):
    """Check if a file is a DOCX document."""
    if not file_path or '.' not in file_path:
        return False
    file_extension = file_path.lower().split('.')[-1]
    return file_extension == 'docx'
