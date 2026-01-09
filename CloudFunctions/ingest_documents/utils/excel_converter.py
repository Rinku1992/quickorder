#!/usr/bin/env python3
"""
Excel to PDF conversion utility for the main pipeline

This module handles the conversion of Excel files to PDF format while preserving
the original formatting, including:
- Number formatting (including fractions like "5 1/2")
- Text alignment and wrapping
- Column widths and row heights
- Basic styling (headers, alternating row colors)

The conversion process:
1. Reads Excel data using openpyxl with data_only=True to get computed values
2. Preserves number formatting, especially for fractions (e.g., "5 1/2" stays as is)
3. Converts the data to a table format using matplotlib
4. Saves as PDF via image conversion
"""

import matplotlib.pyplot as plt
import os
import io
import zipfile
import re
from openpyxl import load_workbook
import xlrd
from utils.utils import convert_image_to_pdf


def _sanitize_excel_styles(excel_file_bytes: bytes) -> bytes:
    """
    Make problematic Excel workbooks parsable by clamping invalid font family values
    in xl/styles.xml to a safe value (Swiss/sans-serif = 2). This addresses cases
    where <family val="N"> is out of the valid 0–14 range and causes openpyxl to fail.

    Returns the original bytes if no changes are needed or if sanitization fails.
    """
    try:
        zin = zipfile.ZipFile(io.BytesIO(excel_file_bytes), "r")
        out_bytes = io.BytesIO()
        zout = zipfile.ZipFile(out_bytes, "w", zipfile.ZIP_DEFLATED)

        fixed = False
        pattern = re.compile(r'(\<family[^>]*val=")(\d+)("[^>]*/?\>)')

        for item in zin.infolist():
            content = zin.read(item.filename)
            if item.filename == "xl/styles.xml":
                xml = content.decode("utf-8", errors="ignore")

                def _clamp_family(match: re.Match) -> str:
                    try:
                        value = int(match.group(2))
                        clamped = value if 0 <= value <= 14 else 2
                        return f"{match.group(1)}{clamped}{match.group(3)}"
                    except Exception:
                        return match.group(0)

                new_xml = pattern.sub(_clamp_family, xml)
                if new_xml != xml:
                    fixed = True
                content = new_xml.encode("utf-8")

            zout.writestr(item, content)

        zin.close()
        zout.close()

        if fixed:
            return out_bytes.getvalue()
    except Exception:
        # Fall through and return original bytes if any sanitization error occurs
        pass

    return excel_file_bytes


def get_excel_data_as_table(excel_file_bytes):
    """
    Read Excel file and return data exactly as it appears, preserving formatting.
    
    This function:
    - Reads the Excel file using openpyxl (.xlsx) or xlrd (.xls) with fallback support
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
        # First try openpyxl for .xlsx files (existing logic)
        try:
            # Sanitize styles to prevent invalid font family values from breaking load
            # (Only needed for .xlsx files which are XML-based)
            sanitized_bytes = _sanitize_excel_styles(excel_file_bytes)

            # Load workbook with openpyxl, data_only=False to preserve formulas and raw values
            workbook = load_workbook(io.BytesIO(sanitized_bytes), data_only=True, keep_vba=False)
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
            
        except Exception as xlsx_error:
            print(f"openpyxl failed, trying xlrd for .xls format: {xlsx_error}")
            
            # Fallback to xlrd for .xls files (no sanitization needed - binary format)
            workbook = xlrd.open_workbook(file_contents=excel_file_bytes)
            sheet = workbook.sheet_by_index(0)
            
            max_row = sheet.nrows
            max_col = sheet.ncols
            
            table_data = []
            for row_num in range(max_row):
                row_data = []
                for col_num in range(max_col):
                    cell = sheet.cell(row_num, col_num)
                    
                    if cell.ctype == xlrd.XL_CELL_EMPTY:
                        cell_value = ""
                    elif cell.ctype == xlrd.XL_CELL_TEXT:
                        cell_value = str(cell.value)
                    elif cell.ctype == xlrd.XL_CELL_NUMBER:
                        if cell.value == int(cell.value):
                            cell_value = str(int(cell.value))
                        else:
                            cell_value = convert_decimal_to_fraction_display(cell.value)
                    elif cell.ctype == xlrd.XL_CELL_DATE:
                        try:
                            date_tuple = xlrd.xldate_as_tuple(cell.value, workbook.datemode)
                            cell_value = f"{date_tuple[1]}/{date_tuple[2]}/{date_tuple[0]}"
                        except:
                            cell_value = str(cell.value)
                    else:
                        cell_value = str(cell.value)
                    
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


def excel_to_pdf_bytes(excel_file_bytes, file_name):
    """
    Convert Excel file bytes directly to PDF bytes
    """
    try:
        # Get Excel data exactly as it appears
        table_data, merged_ranges, max_row, max_col = get_excel_data_as_table(excel_file_bytes)
        if not table_data:
            print(f"Error: Could not read Excel data")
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
        
        # Save to bytes buffer as JPG first
        img_buffer = io.BytesIO()
        plt.savefig(img_buffer, format='jpg', dpi=300, bbox_inches='tight')
        img_buffer.seek(0)
        plt.close()
        
        # Convert JPG to PDF
        pdf_bytes = convert_image_to_pdf(img_buffer.getvalue(), file_name)
        
        return pdf_bytes
        
    except Exception as e:
        print(f"Error converting Excel to PDF: {e}")
        return None


def convert_excel_to_pdf_in_pipeline(gcs_client, excel_file_path, output_path):
    """
    Convert Excel file from GCS to PDF and upload back to GCS
    This is the main function to be used in the pipeline
    """
    print(f"Converting Excel file to PDF: {excel_file_path}")
    
    try:
        # Extract relative path from full GCS path if needed
        if excel_file_path.startswith('gs://'):
            # Parse GCS URI to get relative path
            bucket_name, relative_path = gcs_client.parse_gcs_uri(excel_file_path)
            excel_file_path = relative_path
            print(f"Parsed relative path: {excel_file_path}")
        
        # Check if blob exists before trying to download
        blob = gcs_client._bucket.blob(excel_file_path)
        if not blob.exists():
            print(f"Error: Excel file does not exist at path: {excel_file_path}")
            print(f"Bucket: {gcs_client._bucket.name}")
            return None
        
        # Download Excel file from GCS
        excel_file_bytes = gcs_client.get_file_bytes(excel_file_path)
        if excel_file_bytes is None:
            print(f"Error: Could not download Excel file {excel_file_path}")
            return None
        
        # Get file name for PDF conversion
        file_name = os.path.basename(excel_file_path)
        
        # Convert Excel to PDF bytes
        pdf_bytes = excel_to_pdf_bytes(excel_file_bytes, file_name)
        if pdf_bytes is None:
            print(f"Error: Could not convert Excel to PDF for {excel_file_path}")
            return None
        
        # Upload PDF to GCS
        output_gcs_uri = gcs_client.upload_bytes(
            file_path=output_path,
            data=pdf_bytes,
            content_type="application/pdf"
        )
        
        print(f"PDF uploaded to: {output_gcs_uri}")
        return output_gcs_uri
        
    except Exception as e:
        print(f"Error in Excel to PDF conversion pipeline: {e}")
        return None 
