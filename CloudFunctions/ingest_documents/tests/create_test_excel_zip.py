#!/usr/bin/env python3
"""
Create a ZIP file with the downloaded Excel file and metadata JSON for testing
"""

import zipfile
import json
import os
from datetime import datetime

def create_test_excel_zip():
    """Create ZIP with the downloaded Excel file and metadata"""
    
    # Source Excel file (already downloaded)
    excel_filename = "PO 2.xlsx"
    
    if not os.path.exists(excel_filename):
        print(f"Error: Excel file {excel_filename} not found")
        return None
    
    print(f"Using Excel file: {excel_filename}")
    
    # Create metadata JSON based on the file name and typical header fields
    # Using fields that match the BigQuery header table schema
    metadata = {
        "customer_name": "Cali Acoustics",
        "myfbm_number": "PO-2-CALI-ACOUSTICS",
        "inside_sales_rep": "inside.sales@caliacoustics.com",
        "outside_sales_rep": "outside.sales@caliacoustics.com",
        "branch_contacts": "branch@caliacoustics.com",
        "customer_number": 12345,
        "customer_po": "PO-2",
        "placed_by_customer_name": "John Smith",
        "placed_by_customer_email": "john.smith@caliacoustics.com",
        "placed_by_customer_phone": "555-123-4567",
        "ship_to_name": "Cali Acoustics Warehouse",
        "ship_to_address": "123 Audio Street, Music City, MC 12345",
        "ship_to_email": "warehouse@caliacoustics.com",
        "ship_via": "Ground",
        "requested_delivery_date": "2025-08-15",
        "order_header_notes": "Test Excel file for pipeline testing - Cali Acoustics PO 2"
    }
    
    json_filename = f"metadata_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(json_filename, 'w') as f:
        json.dump(metadata, f, indent=2)
    
    # Create ZIP file
    zip_filename = f"test_excel_cali_acoustics_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    with zipfile.ZipFile(zip_filename, 'w') as zipf:
        zipf.write(excel_filename, excel_filename)
        zipf.write(json_filename, json_filename)
    
    # Clean up individual files
    os.remove(json_filename)
    
    print(f"Created ZIP file: {zip_filename}")
    print(f"Contains: {excel_filename} and {json_filename}")
    
    return zip_filename

def main():
    print("Creating test ZIP with Cali Acoustics Excel file...")
    zip_file = create_test_excel_zip()
    
    if zip_file:
        print(f"\nTest file ready: {zip_file}")
        print("\nUpload command:")
        print(f"gsutil cp {zip_file} gs://st-fbm-us-ap-po-client-intake-dev/")
        
        print("\nThis ZIP contains:")
        print("- Excel file from Cali Acoustics (PO 2.xlsx)")
        print("- JSON metadata with complete header fields")
        print("- Will test the Excel processing pipeline end-to-end")
        
        print("\nExpected pipeline flow:")
        print("1. Excel file detected in ZIP")
        print("2. Excel → JPG → PDF conversion")
        print("3. filetype.json created with 'excel_processed'")
        print("4. Workflow triggered with converted PDF")
        print("5. DocAI splitter processes the PDF")
        print("6. Text extraction uses Excel processor")
        print("7. Data extracted and stored in BigQuery")
    else:
        print("Failed to create ZIP file")

if __name__ == "__main__":
    main() 