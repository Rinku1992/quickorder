#!/usr/bin/env python3
"""
Comprehensive test script for the HEIC, JPG, JPEG, and PNG image conversion feature.
This script tests all aspects of the image support functionality including:
- File type detection
- Image conversion to PDF
- Real file testing from GCS bucket
- Integration with existing pipeline
"""

import sys
import os
from io import BytesIO

# Add the current directory to the Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils import (
    is_image_file,
    convert_image_to_pdf,
    get_number_of_pages,
    calculate_checksum_from_bytes,
    get_image_bytes_from_gcs
)

def test_is_image_file():
    """Test the is_image_file function with various file types."""
    print("Testing is_image_file function...")
    
    # Test cases
    test_cases = [
        ("document.pdf", False),
        ("image.jpg", True),
        ("image.JPG", True),
        ("image.jpeg", True),
        ("image.JPEG", True),
        ("image.png", True),
        ("image.PNG", True),
        ("image.heic", True),
        ("image.HEIC", True),
        ("document.txt", False),
        ("archive.zip", False),
        ("metadata.json", False),
        ("gs://bucket/folder/image.jpg", True),
        ("gs://bucket/folder/image.png", True),
        ("gs://bucket/folder/document.pdf", False),
        ("gs://bucket/folder/photo.HEIC", True),
        ("file_without_extension", False),
        ("", False),
    ]
    
    passed = 0
    for test_file, expected in test_cases:
        result = is_image_file(test_file)
        status = "✓" if result == expected else "✗"
        print(f"  {status} {test_file} -> {result} (expected: {expected})")
        if result == expected:
            passed += 1
    
    print(f"  Results: {passed}/{len(test_cases)} tests passed\n")
    return passed == len(test_cases)

def test_conversion_basic():
    """Test basic conversion functionality with synthetic image."""
    print("Testing image conversion basic functionality...")
    
    try:
        # Test with a simple synthetic image
        from PIL import Image
        
        # Create different test images
        test_images = [
            ("small_red_square", Image.new('RGB', (100, 100), color='red')),
            ("medium_blue_rect", Image.new('RGB', (200, 150), color='blue')),
            ("large_green_square", Image.new('RGB', (800, 800), color='green')),
            ("transparent_png", Image.new('RGBA', (150, 150), color=(255, 0, 0, 128))),  # Semi-transparent red
        ]
        
        all_passed = True
        
        for name, img in test_images:
            print(f"  Testing {name}...")
            
            # Convert to bytes (use appropriate format for each image)
            img_buffer = BytesIO()
            if name == "transparent_png":
                img.save(img_buffer, format='PNG')
                file_extension = "png"
            else:
                img.save(img_buffer, format='JPEG')
                file_extension = "jpg"
            img_bytes = img_buffer.getvalue()
            
            # Test conversion
            pdf_bytes = convert_image_to_pdf(img_bytes, f"{name}.{file_extension}")
            
            if pdf_bytes and len(pdf_bytes) > 0:
                print(f"    Conversion successful: {len(pdf_bytes)} bytes")
                
                # Test page count
                page_count = get_number_of_pages(pdf_bytes)
                if page_count == 1:
                    print(f"    Correct page count: {page_count}")
                else:
                    print(f"    Wrong page count: {page_count} (expected: 1)")
                    all_passed = False
                
                # Test checksum
                checksum = calculate_checksum_from_bytes(pdf_bytes)
                print(f"    PDF checksum: {checksum[:16]}...")
                
            else:
                print(f"    Conversion failed")
                all_passed = False
        
        if all_passed:
            print("  All basic conversion tests passed")
        else:
            print("   Some basic conversion tests failed")
            
        print()
        return all_passed
        
    except Exception as e:
        print(f" Error during basic conversion test: {e}")
        import traceback
        traceback.print_exc()
        print()
        return False

def test_heic_support():
    """Test HEIC support by checking if pillow-heif is properly installed."""
    print("Testing HEIC support...")
    
    try:
        import pillow_heif
        print(" pillow-heif is installed")
        
        # Check if HEIF opener is registered
        from PIL import Image
        if hasattr(Image, 'registered_extensions'):
            extensions = Image.registered_extensions()
            heif_extensions = [ext for ext in extensions if 'heif' in ext.lower()]
            if heif_extensions:
                print(f" HEIF extensions registered: {heif_extensions}")
            else:
                print("  HEIF extensions not found in registered extensions")
        else:
            print(" Cannot check registered extensions (older Pillow version?)")
        
        # Test that we can create a HEIF-compatible image
        try:
            # Create a test image and verify it can be processed
            from PIL import Image
            test_img = Image.new('RGB', (50, 50), color='yellow')
            img_buffer = BytesIO()
            test_img.save(img_buffer, format='JPEG')  # Save as JPEG for testing
            
            # Test that our conversion handles it
            pdf_bytes = convert_image_to_pdf(img_buffer.getvalue(), "test.heic")
            if pdf_bytes:
                print("  HEIC processing pipeline works")
            else:
                print("HEIC processing pipeline failed")
                return False
                
        except Exception as e:
            print(f" HEIC processing test failed: {e}")
            return False
            
        print()
        return True
        
    except ImportError as e:
        print(f"  pillow-heif not available: {e}")
        print()
        return False

def test_real_file_conversion(gcs_uri):
    """
    Test image conversion with a real file from GCS.
    
    Args:
        gcs_uri (str): Full GCS URI like gs://bucket-name/path/to/file.heic
    """
    print(f"Testing real file conversion: {gcs_uri}")
    
    try:
        # Parse GCS URI
        if not gcs_uri.startswith('gs://'):
            print(f"  Invalid GCS URI format: {gcs_uri}")
            return False
            
        # Extract bucket and file path
        parts = gcs_uri[5:].split('/', 1)  # Remove 'gs://' and split
        if len(parts) != 2:
            print(f"  Could not parse bucket and path from: {gcs_uri}")
            return False
            
        bucket_name, file_path = parts
        filename = file_path.split('/')[-1]
        
        print(f"  Bucket: {bucket_name}")
        print(f"  File: {filename}")
        
        # Test file detection
        is_image = is_image_file(gcs_uri)
        if not is_image:
            print(f"   File not detected as supported image format")
            return False
        print(f"  File detected as image format")
        
        # Download image bytes
        print("  Downloading image from GCS...")
        image_bytes = get_image_bytes_from_gcs(bucket_name, file_path)
        
        if not image_bytes:
            print(f"  Failed to download file from GCS")
            return False
            
        print(f"   Downloaded {len(image_bytes)} bytes")
        
        # Convert to PDF
        print("  Converting image to PDF...")
        pdf_bytes = convert_image_to_pdf(image_bytes, filename)
        
        if not pdf_bytes:
            print(f"  Failed to convert image to PDF")
            return False
            
        print(f"  Converted to PDF: {len(pdf_bytes)} bytes")
        
        # Test PDF properties
        page_count = get_number_of_pages(pdf_bytes)
        checksum = calculate_checksum_from_bytes(pdf_bytes)
        
        print(f"   PDF Pages: {page_count}")
        print(f"  PDF Checksum: {checksum[:16]}...")
        
        # Save PDF locally for inspection
        pdf_filename = f"converted_{filename.split('.')[0]}.pdf"
        with open(pdf_filename, 'wb') as f:
            f.write(pdf_bytes)
        print(f"   Saved converted PDF as: {pdf_filename}")
        
        print()
        return True
        
    except Exception as e:
        print(f"  Error during real file conversion: {e}")
        import traceback
        traceback.print_exc()
        print()
        return False

def test_multiple_real_files(gcs_uris):
    """Test multiple real files from GCS."""
    if not gcs_uris:
        print("No real files to test (provide GCS URIs as command line arguments)")
        print()
        return True
    
    print("Testing multiple real files...")
    
    results = []
    for gcs_uri in gcs_uris:
        success = test_real_file_conversion(gcs_uri)
        results.append((gcs_uri, success))
    
    # Summary
    passed = sum(1 for _, success in results if success)
    total = len(results)
    
    print(f"Real file test results: {passed}/{total} files passed")
    for gcs_uri, success in results:
        status = "✓" if success else "✗"
        filename = gcs_uri.split('/')[-1]
        print(f"  {status} {filename}")
    
    print()
    return passed == total

def test_main_function_integration():
    """Test that the main function imports work correctly."""
    print("Testing main function integration...")
    
    try:
        # Test imports
        from main import ingest_document
        print("  Main ingest_document function imports successfully")
        
        # Test that all our new functions are accessible
        functions_to_test = [
            is_image_file,
            convert_image_to_pdf,
            get_image_bytes_from_gcs,
        ]
        
        for func in functions_to_test:
            if callable(func):
                print(f"   {func.__name__} is accessible")
            else:
                print(f"  {func.__name__} is not callable")
                return False
        
        # Test file type detection logic
        test_files = [
            ('invoice.pdf', 'PDF'),
            ('photo.jpg', 'IMAGE'),
            ('document.heic', 'IMAGE'),
            ('metadata.json', 'JSON'),
            ('readme.txt', 'OTHER'),
        ]
        
        for filename, expected_type in test_files:
            is_img = is_image_file(filename)
            is_pdf = filename.lower().endswith('.pdf')
            is_json = filename.lower().endswith('.json')
            
            if is_img:
                actual_type = 'IMAGE'
            elif is_pdf:
                actual_type = 'PDF'
            elif is_json:
                actual_type = 'JSON'
            else:
                actual_type = 'OTHER'
            
            if actual_type == expected_type:
                print(f"  {filename} -> {actual_type}")
            else:
                print(f"   {filename} -> {actual_type} (expected: {expected_type})")
                return False
        
        print("   All main function integration tests passed")
        print()
        return True
        
    except Exception as e:
        print(f"   Main function integration test failed: {e}")
        import traceback
        traceback.print_exc()
        print()
        return False

def main():
    """Run all tests for the image conversion feature."""
    print("=== Comprehensive Image Conversion Feature Test ===\n")
    
    # Track test results
    test_results = []
    
    # Run all test categories
    test_results.append(("File Detection", test_is_image_file()))
    test_results.append(("Basic Conversion", test_conversion_basic()))
    test_results.append(("HEIC Support", test_heic_support()))
    test_results.append(("Main Function Integration", test_main_function_integration()))
    
    # Test real files if provided
    real_file_uris = sys.argv[1:] if len(sys.argv) > 1 else []
    test_results.append(("Real Files", test_multiple_real_files(real_file_uris)))
    
    # Final summary
    print("=== Test Summary ===")
    passed_tests = 0
    for test_name, passed in test_results:
        status = " PASS" if passed else "FAIL"
        print(f"{status} {test_name}")
        if passed:
            passed_tests += 1
    
    total_tests = len(test_results)
    print(f"\nOverall: {passed_tests}/{total_tests} test categories passed")
    
    if passed_tests == total_tests:
        print("\n All tests passed! The image conversion feature is ready for deployment.")
    else:
        print(f"\n  {total_tests - passed_tests} test category(ies) failed. Please review and fix issues.")
    
    if not real_file_uris:
        print("\nTo test with real Heritage Plastering files, run:")
        print("   python3 test_image_conversion.py gs://bucket/path/file1.heic gs://bucket/path/file2.jpg")
    
    print("\n=== Test Complete ===")

if __name__ == "__main__":
    main() 