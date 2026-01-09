#!/usr/bin/env python3
"""
Batch convert Excel files to JPG images and PDFs from GCS directories
"""

import matplotlib.pyplot as plt
import os
import io
from services.cloud_storage import GCSFileManager
from google.cloud import storage
from openpyxl import load_workbook
from utils.utils import convert_image_to_pdf, is_image_file

def get_excel_data_as_table(excel_file_bytes):
    """
    Read Excel file and return data exactly as it appears, preserving formatting.
    
    This function:
    - Reads the Excel file using openpyxl
    - Preserves number formatting, especially for fractions (e.g., "5 1/2")
    - Keeps empty cells as empty strings (not NaN)
    - Returns data exactly as it appears in Excel
    
    Args:
        excel_file_bytes (bytes): The Excel file content as bytes
        
    Returns:
        tuple: (table_data, None, max_row, max_col) where:
            - table_data: List of lists containing the Excel data
            - None: Reserved for future use
            - max_row: Number of rows in the data
            - max_col: Number of columns in the data
    """
    try:
        # Load workbook with openpyxl, data_only=False to preserve formulas and raw values
        workbook = load_workbook(io.BytesIO(excel_file_bytes), data_only=False, keep_vba=False)
        sheet = workbook.active
        
        # Find the actual data range (non-empty cells)
        max_row = 1
        max_col = 1
        
        for row in sheet.iter_rows():
            for cell in row:
                if cell.value is not None:
                    max_row = max(max_row, cell.row)
                    max_col = max(max_col, cell.column)
        
        # Extract data exactly as it appears
        table_data = []
        for row_num in range(1, max_row + 1):
            row_data = []
            for col_num in range(1, max_col + 1):
                cell = sheet.cell(row=row_num, column=col_num)
                
                # Enhanced fraction preservation logic
                if cell.value is not None:
                    # Check if the cell contains a fraction
                    if isinstance(cell.value, str) and '/' in str(cell.value):
                        cell_value = str(cell.value)  # Keep fraction as string
                    elif hasattr(cell, 'number_format') and cell.number_format and '/' in str(cell.number_format):
                        # Handle Excel fraction format - get displayed value
                        cell_value = get_cell_display_value(cell)
                    elif hasattr(cell, 'number_format') and cell.number_format and 'fraction' in str(cell.number_format).lower():
                        # Handle Excel fraction format (alternative check)
                        cell_value = get_cell_display_value(cell)
                    else:
                        # For other values, convert to string
                        cell_value = str(cell.value)
                else:
                    cell_value = ""
                
                row_data.append(cell_value)
            table_data.append(row_data)
        
        return table_data, None, max_row, max_col
        
    except Exception as e:
        print(f"Error reading Excel file: {e}")
        return None, None, 0, 0


def get_cell_display_value(cell):
    """Get the displayed value from Excel cell (what user sees)"""
    try:
        # Check if this is a fraction format
        if hasattr(cell, 'number_format') and cell.number_format and '/' in str(cell.number_format):
            # This is a fraction format - convert decimal back to Excel's fraction display
            if isinstance(cell.value, (int, float)):
                return convert_decimal_to_fraction_display(cell.value)
            else:
                return str(cell.value)
        else:
            return str(cell.value)
    except:
        return str(cell.value)


def convert_decimal_to_fraction_display(decimal_value):
    """Convert decimal back to Excel's fraction display format (e.g., 5.5 -> '5 1/2')"""
    if decimal_value == 0:
        return "0"
    
    # Handle whole numbers
    if decimal_value == int(decimal_value):
        return str(int(decimal_value))
    
    # Handle mixed numbers (e.g., 5.5 -> "5 1/2")
    whole_part = int(decimal_value)
    decimal_part = decimal_value - whole_part
    
    # Convert decimal part to fraction
    from fractions import Fraction
    fraction = Fraction(decimal_part).limit_denominator(16)  # Limit to common fractions
    
    if whole_part == 0:
        return str(fraction)
    else:
        return f"{whole_part} {fraction}"

def calculate_column_widths(headers, data):
    """
    Calculate optimal column widths based on content to ensure all text is visible
    """
    column_widths = []
    
    for col_idx in range(len(headers)):
        max_width = len(str(headers[col_idx])) if headers[col_idx] else 10
        
        # Check data rows
        for row in data:
            if col_idx < len(row):
                cell_content = str(row[col_idx])
                # Use full text length for width calculation
                max_width = max(max_width, len(cell_content))
        
        # Set more generous minimum and maximum widths
        column_widths.append(max(15, min(max_width + 5, 80)))  # Add padding and increase max width
    
    return column_widths

def wrap_text(text, max_width, is_description=False):
    """
    Keep text on a single line without wrapping
    """
    if not text:
        return ""
    
    # Return the text as is, without any line breaks or wrapping
    return str(text)

def excel_to_jpg_from_gcs(gcs_client, bucket_name, file_path, output_bucket, output_path):
    """
    Convert Excel table from GCS to JPG image and upload back to GCS
    """
    print(f"Converting Excel file: {file_path}")
    
    # Download Excel file from GCS
    excel_file_bytes = gcs_client.get_file_bytes(file_path)
    if excel_file_bytes is None:
        print(f"Error: Could not download file {file_path}")
        return None
    
    try:
        # Get Excel data exactly as it appears
        table_data, merged_ranges, max_row, max_col = get_excel_data_as_table(excel_file_bytes)
        if not table_data:
            print(f"Error: Could not read Excel data from {file_path}")
            return None
        
        # Prepare data for table (first row as headers, rest as data)
        if len(table_data) > 0:
            headers = table_data[0]
            data = table_data[1:] if len(table_data) > 1 else []
        else:
            headers = []
            data = []
        
        # Calculate optimal column widths
        column_widths = calculate_column_widths(headers, data)
        
        # Wrap text in headers and data
        wrapped_headers = [wrap_text(header, width) for header, width in zip(headers, column_widths)]
        wrapped_data = []
        for row in data:
            wrapped_row = []
            for col_idx, cell_content in enumerate(row):
                if col_idx < len(column_widths):
                    # Check if this is a description column
                    header_text = headers[col_idx].lower() if col_idx < len(headers) else ""
                    is_description = any(keyword in header_text for keyword in ['description', 'desc', 'details', 'notes', 'comments'])
                    
                    wrapped_row.append(wrap_text(cell_content, column_widths[col_idx], is_description))
                else:
                    wrapped_row.append(str(cell_content))
            wrapped_data.append(wrapped_row)
        
        # Calculate figure size based on content
        total_width = sum(column_widths)
        num_rows = len(data) + 1  # +1 for header
        
        fig_width = max(12, min(total_width * 0.3, 20))  # Scale width based on content
        fig_height = max(8, min(num_rows * 0.4, 15))     # Scale height based on content
        
        # Create figure and axis
        fig, ax = plt.subplots(figsize=(fig_width, fig_height))
        ax.axis('tight')
        ax.axis('off')
        
        # Create table
        table = ax.table(cellText=wrapped_data, 
                        colLabels=wrapped_headers,
                        cellLoc='center',
                        loc='center',
                        colWidths=[width/total_width for width in column_widths])
        
        # Style the table
        table.auto_set_font_size(False)
        table.set_fontsize(10)
        table.scale(1.2, 1.5)
        
        # Style header row
        for i in range(len(wrapped_headers)):
            table[(0, i)].set_facecolor('#4472C4')  # Excel blue
            table[(0, i)].set_text_props(weight='bold', color='white')
        
        # Style data rows with alternating colors
        for i in range(1, len(wrapped_data) + 1):
            for j in range(len(wrapped_headers)):
                if i % 2 == 0:
                    table[(i, j)].set_facecolor('#F2F2F2')  # Light gray
                else:
                    table[(i, j)].set_facecolor('white')
        
        # Remove all borders for clean appearance
        for i in range(len(wrapped_data) + 1):
            for j in range(len(wrapped_headers)):
                table[(i, j)].set_edgecolor('none')
        
        # Save to bytes buffer
        img_buffer = io.BytesIO()
        plt.savefig(img_buffer, format='jpg', dpi=300, bbox_inches='tight')
        img_buffer.seek(0)
        plt.close()
        
        # Upload to GCS
        output_gcs_uri = gcs_client.upload_bytes(
            file_path=output_path,
            data=img_buffer.getvalue(),
            content_type="image/jpeg"
        )
        
        print(f"Image uploaded to: {output_gcs_uri}")
        return output_gcs_uri
        
    except Exception as e:
        print(f"Error converting {file_path}: {e}")
        return None

def get_excel_files_from_directory(bucket_name, directory_path):
    """
    Get all Excel files from a GCS directory
    """
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    
    excel_files = []
    blobs = bucket.list_blobs(prefix=directory_path)
    
    for blob in blobs:
        if blob.name.lower().endswith(('.xlsx', '.xls')):
            excel_files.append(blob.name)
    
    return excel_files

def convert_jpg_to_pdf(gcs_client, bucket_name, jpg_path, output_path):
    """
    Convert JPG image to PDF and upload to GCS
    """
    print(f"Converting JPG to PDF: {jpg_path}")
    
    # Download JPG file from GCS
    jpg_file_bytes = gcs_client.get_file_bytes(jpg_path)
    if jpg_file_bytes is None:
        print(f"Error: Could not download JPG file {jpg_path}")
        return None
    
    try:
        # Convert JPG to PDF
        pdf_bytes = convert_image_to_pdf(jpg_file_bytes, os.path.basename(jpg_path))
        
        # Upload PDF to GCS
        output_gcs_uri = gcs_client.upload_bytes(
            file_path=output_path,
            data=pdf_bytes,
            content_type="application/pdf"
        )
        
        print(f"PDF uploaded to: {output_gcs_uri}")
        return output_gcs_uri
        
    except Exception as e:
        print(f"Error converting JPG to PDF {jpg_path}: {e}")
        return None

def process_images_to_pdfs(gcs_client, bucket_name, image_directory, output_base):
    """
    Process all image files in a directory and convert them to PDFs
    """
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    
    image_files = []
    blobs = bucket.list_blobs(prefix=image_directory)
    
    for blob in blobs:
        if is_image_file(blob.name):
            image_files.append(blob.name)
    
    if not image_files:
        print(f"No image files found in {image_directory}")
        return 0, 0
    
    print(f"Found {len(image_files)} image files to convert to PDFs")
    
    total_processed = 0
    total_success = 0
    
    for image_file in image_files:
        total_processed += 1
        
        # Create output path
        file_name = os.path.basename(image_file)
        base_name = os.path.splitext(file_name)[0]
        output_path = f"{output_base}/{base_name}.pdf"
        
        # Convert image to PDF
        result = convert_jpg_to_pdf(
            gcs_client=gcs_client,
            bucket_name=bucket_name,
            jpg_path=image_file,
            output_path=output_path
        )
        
        if result:
            total_success += 1
            print(f"Success: {file_name} -> {output_path}")
        else:
            print(f" Failed: {file_name}")
    
    return total_processed, total_success

def process_customer_excel_files():
    """
    Process Excel files from both customer directories and convert to PDFs
    """
    bucket_name = "st-fbm-us-ap-po-client-intake-dev"
    gcs_client = GCSFileManager(bucket=bucket_name)
    
    # Input directories
    input_directories = [
        "Phase 2 QOE - 20250605/Cali Acoustics",
        "Phase 2 QOE - 20250605/Total Building System"
    ]
    
    # Output directories
    jpg_output_base = "excel_training_data"
    pdf_output_base = "excel_training_pdfs"
    
    total_excel_processed = 0
    total_excel_success = 0
    total_pdf_processed = 0
    total_pdf_success = 0
    
    # Step 1: Convert Excel files to JPG images
    print(f"\n{'='*60}")
    print(f"STEP 1: CONVERTING EXCEL FILES TO JPG IMAGES")
    print(f"{'='*60}")
    
    for input_dir in input_directories:
        print(f"\nProcessing directory: {input_dir}")
        
        # Get customer name from directory
        customer_name = input_dir.split('/')[-1]
        
        # Get all Excel files in this directory
        excel_files = get_excel_files_from_directory(bucket_name, input_dir)
        
        if not excel_files:
            print(f"No Excel files found in {input_dir}")
            continue
        
        print(f"Found {len(excel_files)} Excel files")
        
        for excel_file in excel_files:
            total_excel_processed += 1
            
            # Create output path
            file_name = os.path.basename(excel_file)
            base_name = os.path.splitext(file_name)[0]
            output_path = f"{jpg_output_base}/{customer_name}/{customer_name}_{base_name}.jpg"
            
            # Convert Excel to JPG
            result = excel_to_jpg_from_gcs(
                gcs_client=gcs_client,
                bucket_name=bucket_name,
                file_path=excel_file,
                output_bucket=bucket_name,
                output_path=output_path
            )
            
            if result:
                total_excel_success += 1
                print(f"Success: {file_name} -> {output_path}")
            else:
                print(f" Failed: {file_name}")
    
    # Step 2: Convert JPG images to PDFs
    print(f"\n{'='*60}")
    print(f"STEP 2: CONVERTING JPG IMAGES TO PDFS")
    print(f"{'='*60}")
    
    for input_dir in input_directories:
        customer_name = input_dir.split('/')[-1]
        jpg_directory = f"{jpg_output_base}/{customer_name}"
        pdf_directory = f"{pdf_output_base}/{customer_name}"
        
        print(f"\nProcessing JPGs from: {jpg_directory}")
        
        # Convert JPGs to PDFs
        processed, success = process_images_to_pdfs(
            gcs_client=gcs_client,
            bucket_name=bucket_name,
            image_directory=jpg_directory,
            output_base=pdf_directory
        )
        
        total_pdf_processed += processed
        total_pdf_success += success
    
    # Summary
    print(f"\n{'='*60}")
    print(f"PROCESSING COMPLETE")
    print(f"{'='*60}")
    print(f"Excel to JPG:")
    print(f"  Total files processed: {total_excel_processed}")
    print(f"  Successful conversions: {total_excel_success}")
    print(f"  Failed conversions: {total_excel_processed - total_excel_success}")
    print(f"  Output location: gs://{bucket_name}/{jpg_output_base}/")
    print(f"\nJPG to PDF:")
    print(f"  Total files processed: {total_pdf_processed}")
    print(f"  Successful conversions: {total_pdf_success}")
    print(f"  Failed conversions: {total_pdf_processed - total_pdf_success}")
    print(f"  Output location: gs://{bucket_name}/{pdf_output_base}/")
    print(f"\nPDFs are ready for DocAI model training!")

def main():
    process_customer_excel_files()

if __name__ == "__main__":
    main() 