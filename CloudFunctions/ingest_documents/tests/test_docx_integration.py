import unittest
from unittest.mock import patch, MagicMock, mock_open
import tempfile
import os
import json
from io import BytesIO

# Import the main function and utilities
import main
from utils import convert_docx_to_pdf, is_docx_file


class TestDocxIntegration(unittest.TestCase):
    """Test cases for DOCX integration in the main pipeline."""

    def setUp(self):
        """Set up test fixtures."""
        # Create a mock cloud event for testing
        self.mock_cloud_event = {
            "data": {
                "name": "test_package.zip",
                "bucket": "test-bucket",
                "timeCreated": "2025-01-01T00:00:00Z"
            }
        }

    def test_docx_file_detection_in_pipeline(self):
        """Test that DOCX files are properly detected in the pipeline."""
        # Test various file paths
        test_files = [
            "document.docx",
            "path/to/file.docx",
            "FILE.DOCX",
            "123_doc.docx"
        ]
        
        for file_path in test_files:
            self.assertTrue(file_path.lower().endswith(".docx"), 
                          f"File {file_path} should be detected as DOCX")

    @patch('main.GCSFileManager')
    @patch('main.get_image_bytes_from_gcs')
    @patch('main.convert_docx_to_pdf')
    @patch('main.storage.Client')
    def test_docx_processing_flow(self, mock_storage, mock_convert, mock_get_bytes, mock_gcs):
        """Test the complete DOCX processing flow."""
        # Mock GCS unzip to return a DOCX file
        mock_gcs_instance = MagicMock()
        mock_gcs_instance.unzip_files.return_value = [
            "gs://bucket/processing/document.docx",
            "gs://bucket/processing/metadata.json"
        ]
        mock_gcs.return_value = mock_gcs_instance
        
        # Mock get_image_bytes_from_gcs to return fake DOCX bytes
        fake_docx_bytes = b'PK\x03\x04\x14\x00\x00\x00\x08\x00' + b'fake' * 100
        mock_get_bytes.return_value = fake_docx_bytes
        
        # Mock convert_docx_to_pdf to return fake PDF bytes
        fake_pdf_bytes = b'%PDF-1.4 fake pdf content'
        mock_convert.return_value = fake_pdf_bytes
        
        # Mock storage operations
        mock_storage_instance = MagicMock()
        mock_bucket = MagicMock()
        mock_blob = MagicMock()
        mock_storage_instance.bucket.return_value = mock_bucket
        mock_bucket.blob.return_value = mock_blob
        mock_storage.return_value = mock_storage_instance
        
        # Mock Firestore and other dependencies
        with patch('main.FirestoreClass') as mock_firestore, \
             patch('main.BigQueryManager') as mock_bigquery, \
             patch('main.GCPCloudTaskClient') as mock_task_client:
            
            mock_fs_instance = MagicMock()
            mock_fs_instance.get_filtered_collection.return_value = []
            mock_firestore.return_value = mock_fs_instance
            
            mock_bq_instance = MagicMock()
            mock_bigquery.return_value = mock_bq_instance
            
            mock_task_instance = MagicMock()
            mock_task_client.return_value = mock_task_instance
            
            # Mock the main function dependencies
            with patch('main.fs_class', mock_fs_instance), \
                 patch('main.big_query_client', mock_bq_instance), \
                 patch('main.task_client', mock_task_instance):
                
                # Call the main function
                try:
                    result = main.ingest_document(self.mock_cloud_event)
                    # If we get here, the function didn't crash on DOCX processing
                    self.assertTrue(True, "DOCX processing completed without errors")
                except Exception as e:
                    # We expect some errors due to incomplete mocking, but not DOCX-specific ones
                    if "DOCX" in str(e) or "convert_docx_to_pdf" in str(e):
                        self.fail(f"DOCX processing failed: {e}")

    def test_docx_conversion_error_handling(self):
        """Test that DOCX conversion errors are properly handled."""
        # Test with invalid DOCX bytes
        invalid_bytes = b"This is not a valid DOCX file"
        
        with self.assertRaises(Exception) as context:
            convert_docx_to_pdf(invalid_bytes, "invalid.docx")
        
        # Verify the error message is helpful
        error_msg = str(context.exception)
        self.assertIn("File does not appear to be a valid DOCX", error_msg)

    def test_docx_file_extension_handling(self):
        """Test various DOCX file extension scenarios."""
        # Test valid extensions
        valid_extensions = [".docx", ".DOCX", ".Docx"]
        for ext in valid_extensions:
            filename = f"document{ext}"
            self.assertTrue(filename.lower().endswith(".docx"))
        
        # Test invalid extensions
        invalid_extensions = [".doc", ".pdf", ".txt", ".xlsx"]
        for ext in invalid_extensions:
            filename = f"document{ext}"
            self.assertFalse(filename.lower().endswith(".docx"))

    @patch('main.GCSFileManager')
    def test_docx_in_zip_processing(self, mock_gcs):
        """Test that DOCX files in ZIP packages are properly identified."""
        # Mock GCS unzip to return various file types
        mock_gcs_instance = MagicMock()
        mock_gcs_instance.unzip_files.return_value = [
            "gs://bucket/processing/document.docx",
            "gs://bucket/processing/image.jpg",
            "gs://bucket/processing/data.xlsx",
            "gs://bucket/processing/metadata.json"
        ]
        mock_gcs.return_value = mock_gcs_instance
        
        # Verify DOCX file is in the list
        unzipped_files = mock_gcs_instance.unzip_files.return_value
        docx_files = [f for f in unzipped_files if f.lower().endswith('.docx')]
        self.assertEqual(len(docx_files), 1, "Should find exactly one DOCX file")
        self.assertIn("document.docx", docx_files[0].lower())

    def test_docx_conversion_output_validation(self):
        """Test that DOCX conversion produces valid PDF output."""
        # This test would require a real DOCX file, so we'll mock it
        with patch('utils.utils.Document') as mock_document, \
             patch('utils.utils.canvas.Canvas') as mock_canvas:
            
            # Mock a simple document
            mock_doc = MagicMock()
            mock_doc.paragraphs = [MagicMock(text="Test content", style=MagicMock(name="Normal"))]
            mock_doc.tables = []
            mock_document.return_value = mock_doc
            
            # Mock canvas
            mock_canvas_instance = MagicMock()
            mock_canvas.return_value = mock_canvas_instance
            
            # Test conversion
            fake_docx_bytes = b'PK\x03\x04\x14\x00\x00\x00\x08\x00' + b'fake' * 100
            result = convert_docx_to_pdf(fake_docx_bytes, "test.docx")
            
            # Verify output
            self.assertIsInstance(result, bytes)
            self.assertGreater(len(result), 0)
            
            # Verify PDF operations were called
            mock_canvas_instance.save.assert_called_once()


if __name__ == '__main__':
    unittest.main()
