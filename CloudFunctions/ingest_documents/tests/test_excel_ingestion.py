#!/usr/bin/env python3
"""
Comprehensive test for the Excel processing pipeline
Tests environment setup, imports, and basic functionality
"""

import os
import sys
import json
import tempfile
import zipfile
from datetime import datetime
import openpyxl
import io

# Add parent directory to path for imports
sys.path.append('..')

def setup_environment():
    """Set up environment variables for testing"""
    print("=" * 70)
    print("SETTING UP TEST ENVIRONMENT")
    print("=" * 70)
    
    # Set environment variables for testing
    os.environ['VERSION'] = 'local'
    os.environ['PROJECT_ID'] = 'st-fbm-us-ap-po-client-intake-dev'
    os.environ['EXCEL_EXTRACTOR_PROCESSOR_ID'] = 'a8580231f29eee8c'
    os.environ['EXCEL_EXTRACTOR_PROCESSOR_VERSION_ID'] = 'pretrained-ocr-v1.1-2020-09-23'
    
    print("Environment variables set:")
    print(f"   VERSION: {os.environ.get('VERSION')}")
    print(f"   PROJECT_ID: {os.environ.get('PROJECT_ID')}")
    print(f"   EXCEL_EXTRACTOR_PROCESSOR_ID: {os.environ.get('EXCEL_EXTRACTOR_PROCESSOR_ID')}")
    
    return True

def create_test_zip_files():
    """Create test ZIP files for both Excel and PDF processing"""
    print("\n" + "=" * 70)
    print("CREATING TEST ZIP FILES")
    print("=" * 70)
    
    test_files = {}
    
    # Test Case 1: Excel ZIP (simulated)
    print("\nCreating Excel test ZIP...")
    excel_zip_path = create_zip_with_file(
        file_bytes=b"simulated excel content",
        file_name="test_excel.xlsx",
        metadata={
            "customer_name": "Test Customer",
            "document_type": "purchase_order",
            "file_type": "excel_converted",
            "test_mode": True
        }
    )
    test_files['excel'] = excel_zip_path
    print(f"Excel test ZIP created: {excel_zip_path}")
    
    # Test Case 2: PDF ZIP (simulated)
    print("\n Creating PDF test ZIP...")
    pdf_zip_path = create_zip_with_file(
        file_bytes=b"simulated pdf content",
        file_name="test_pdf.pdf",
        metadata={
            "customer_name": "Test Customer",
            "document_type": "purchase_order",
            "file_type": "pdf",
            "test_mode": True
        }
    )
    test_files['pdf'] = pdf_zip_path
    print(f"PDF test ZIP created: {pdf_zip_path}")
    
    return test_files

def create_zip_with_file(file_bytes, file_name, metadata):
    """Create a ZIP file with the given file and metadata"""
    with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as temp_zip:
        with zipfile.ZipFile(temp_zip.name, 'w') as zip_file:
            # Add the file
            zip_file.writestr(file_name, file_bytes)
            # Add metadata
            zip_file.writestr('metadata.json', json.dumps(metadata, indent=2))
        
        return temp_zip.name

def test_cloud_function_import():
    """Test if cloud function can be imported"""
    print("\n" + "=" * 70)
    print("TESTING CLOUD FUNCTION IMPORT")
    print("=" * 70)
    
    try:
        # Try to import main module
        import main
        print(" Cloud function module imported successfully")
        
        # Check if required functions exist
        if hasattr(main, 'ingest_document'):
            print(" ingest_document function found")
        else:
            print("ingest_document function not found")
            return False
            
        return True
        
    except Exception as e:
        print(f" Error importing cloud function: {e}")
        return False

def test_excel_converter_import():
    """Test if Excel converter can be imported"""
    print("\n" + "=" * 70)
    print("TESTING EXCEL CONVERTER IMPORT")
    print("=" * 70)
    
    try:
        # Try to import Excel converter
        from utils.excel_converter import convert_excel_to_pdf_in_pipeline
        print(" Excel converter module imported successfully")
        print("convert_excel_to_pdf_in_pipeline function found")
        return True
        
    except Exception as e:
        print(f" Error importing Excel converter: {e}")
        return False

def test_cloud_storage_import():
    """Test if cloud storage can be imported"""
    print("\n" + "=" * 70)
    print("TESTING CLOUD STORAGE IMPORT")
    print("=" * 70)
    
    try:
        # Try to import cloud storage
        from services.cloud_storage import GCSFileManager
        print(" Cloud storage module imported successfully")
        print(" GCSFileManager class found")
        return True
        
    except Exception as e:
        print(f" Error importing cloud storage: {e}")
        return False

def test_environment_configuration():
    """Test environment configuration"""
    print("\n" + "=" * 70)
    print("TESTING ENVIRONMENT CONFIGURATION")
    print("=" * 70)
    
    required_vars = [
        'VERSION',
        'PROJECT_ID', 
        'EXCEL_EXTRACTOR_PROCESSOR_ID',
        'EXCEL_EXTRACTOR_PROCESSOR_VERSION_ID'
    ]
    
    missing_vars = []
    for var in required_vars:
        if not os.environ.get(var):
            missing_vars.append(var)
    
    if missing_vars:
        print(f" Missing environment variables: {missing_vars}")
        return False
    else:
        print(" All required environment variables are set")
        return True

def test_file_structure():
    """Test if required files exist"""
    print("\n" + "=" * 70)
    print("TESTING FILE STRUCTURE")
    print("=" * 70)
    
    required_files = [
        '../main.py',
        '../utils/excel_converter.py',
        '../requirements.txt',
        '../services/cloud_storage.py'
    ]
    
    missing_files = []
    for file_path in required_files:
        if not os.path.exists(file_path):
            missing_files.append(file_path)
    
    if missing_files:
        print(f"Missing files: {missing_files}")
        return False
    else:
        print("All required files exist")
        return True

def test_fraction_preservation():
    """Test that fractions are preserved during Excel conversion"""
    print("\n" + "=" * 70)
    print("TESTING FRACTION PRESERVATION")
    print("=" * 70)
    
    try:
        # Import the Excel converter
        from utils.excel_converter import get_excel_data_as_table
        from openpyxl import Workbook
        
        # Create test Excel file with fractions
        print("Creating test Excel file with fractions...")
        wb = Workbook()
        ws = wb.active
        
        # Add test data with fractions
        test_data = [
            ['Item', 'Quantity', 'Description'],
            ['Item 1', '5 1/2', 'Five and a half units'],
            ['Item 2', '3 1/4', 'Three and a quarter units'],
            ['Item 3', '2 3/8', 'Two and three eighths'],
            ['Item 4', '10', 'Ten whole units'],  # Add back the regular number
        ]
        
        for row_idx, row_data in enumerate(test_data, 1):
            for col_idx, value in enumerate(row_data, 1):
                ws.cell(row=row_idx, column=col_idx, value=value)
        
        # Save to bytes
        excel_bytes = io.BytesIO()
        wb.save(excel_bytes)
        excel_bytes.seek(0)
        
        # Convert Excel to table data
        print("Converting Excel to table data...")
        table_data, merged_ranges, max_row, max_col = get_excel_data_as_table(excel_bytes.getvalue())
        
        if not table_data:
            print("Failed to read Excel data")
            return False
        
        # Debug: Print the actual data we got
        print("Debug - Actual table data:")
        for i, row in enumerate(table_data):
            print(f"  Row {i}: {row}")
        
        # Check fraction preservation
        print("Checking fraction preservation...")
        expected_fractions = ['5 1/2', '3 1/4', '2 3/8']
        actual_quantities = []
        
        # Extract quantities from the data (skip header row)
        for row in table_data[1:]:  # Skip header
            if len(row) > 1:
                actual_quantities.append(row[1])  # Quantity is in second column
        
        print(f"Debug - Actual quantities: {actual_quantities}")
        
        # Verify fractions are preserved
        preserved_count = 0
        for expected, actual in zip(expected_fractions, actual_quantities):
            if actual == expected:
                print(f" '{expected}' preserved correctly")
                preserved_count += 1
            else:
                print(f" '{expected}' was converted to '{actual}'")
        
        # Verify regular numbers are unaffected
        if len(actual_quantities) > 3 and actual_quantities[3] == '10':
            print(f"Regular number '10' unaffected")
            preserved_count += 1
        else:
            print(f"Regular number '10' was affected: '{actual_quantities[3] if len(actual_quantities) > 3 else 'N/A'}'")
        
        # Check for decimal conversion
        decimal_conversions = 0
        for quantity in actual_quantities:
            if '/' in quantity or ' ' in quantity:
                if '.' in quantity:
                    print(f" Fraction '{quantity}' contains decimal point")
                    decimal_conversions += 1
        
        # Determine test result
        total_checks = len(expected_fractions) + 1  # +1 for regular number
        success = preserved_count == total_checks and decimal_conversions == 0
        
        if success:
            print(f"Fraction preservation test PASSED: {preserved_count}/{total_checks} checks passed")
        else:
            print(f"Fraction preservation test FAILED: {preserved_count}/{total_checks} checks passed, {decimal_conversions} decimal conversions found")
        
        return success
        
    except Exception as e:
        print(f"Error during fraction preservation test: {e}")
        import traceback
        traceback.print_exc()
        return False

def cleanup_test_files(test_files):
    """Clean up test files"""
    print("\n" + "=" * 70)
    print("CLEANING UP TEST FILES")
    print("=" * 70)
    
    for file_type, file_path in test_files.items():
        if file_path and os.path.exists(file_path):
            try:
                os.unlink(file_path)
                print(f" Cleaned up {file_type} test file: {file_path}")
            except Exception as e:
                print(f" Error cleaning up {file_type} test file: {e}")

def main():
    """Run all tests"""
    print("EXCEL INGESTION PIPELINE TESTING")
    print("=" * 70)
    
    # Track test results
    test_results = {}
    
    # Test 1: Environment setup
    test_results['environment'] = setup_environment()
    
    # Test 2: Environment configuration
    test_results['config'] = test_environment_configuration()
    
    # Test 3: File structure
    test_results['structure'] = test_file_structure()
    
    # Test 4: Cloud function import
    test_results['function'] = test_cloud_function_import()
    
    # Test 5: Excel converter import
    test_results['excel_converter'] = test_excel_converter_import()
    
    # Test 6: Cloud storage import
    test_results['cloud_storage'] = test_cloud_storage_import()
    
    # Test 7: Create test files
    test_files = create_test_zip_files()
    test_results['files'] = any(test_files.values())
    
    # Test 8: Fraction preservation
    test_results['fraction_preservation'] = test_fraction_preservation()
    
    # Cleanup
    cleanup_test_files(test_files)
    
    # Summary
    print("\n" + "=" * 70)
    print(" TEST RESULTS SUMMARY")
    print("=" * 70)
    
    for test_name, result in test_results.items():
        status = " PASSED" if result else " FAILED"
        print(f"   {test_name.upper()}: {status}")
    
    all_passed = all(test_results.values())
    
    if all_passed:
        print("\n ALL TESTS PASSED! Excel ingestion pipeline is ready for deployment.")
        return True
    else:
        print("\n Some tests failed. Please check the implementation.")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1) 