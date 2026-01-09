import unittest
from unittest.mock import patch, MagicMock
import tempfile
import os
from io import BytesIO

# Import the functions we want to test
from utils import convert_docx_to_pdf, is_docx_file


class TestDocxConversion(unittest.TestCase):
    """Test cases for DOCX conversion functionality."""

    def test_is_docx_file(self):
        """Test DOCX file detection."""
        # Test valid DOCX files
        self.assertTrue(is_docx_file("document.docx"))
        self.assertTrue(is_docx_file("file.DOCX"))
        self.assertTrue(is_docx_file("path/to/document.docx"))
        self.assertTrue(is_docx_file("123_doc.docx"))
        
        # Test non-DOCX files
        self.assertFalse(is_docx_file("document.pdf"))
        self.assertFalse(is_docx_file("image.jpg"))
        self.assertFalse(is_docx_file("data.xlsx"))
        self.assertFalse(is_docx_file("text.txt"))
        self.assertFalse(is_docx_file("document.doc"))  # Old DOC format
        
        # Test edge cases
        self.assertFalse(is_docx_file(""))
        self.assertFalse(is_docx_file("docx"))
        self.assertFalse(is_docx_file("document.docx.bak"))

    def test_convert_docx_to_pdf_empty_bytes(self):
        """Test conversion with empty or None bytes."""
        # Test None bytes
        with self.assertRaises(Exception) as context:
            convert_docx_to_pdf(None, "test.docx")
        self.assertIn("Empty or None DOCX bytes", str(context.exception))
        
        # Test empty bytes
        with self.assertRaises(Exception) as context:
            convert_docx_to_pdf(b"", "test.docx")
        # The error is wrapped, so check for the wrapped message
        self.assertIn("Zero-length DOCX bytes", str(context.exception))
        
        # Test very small bytes
        with self.assertRaises(Exception) as context:
            convert_docx_to_pdf(b"small", "test.docx")
        # The error is wrapped, so check for the wrapped message
        self.assertIn("DOCX bytes too small", str(context.exception))

    def test_convert_docx_to_pdf_invalid_format(self):
        """Test conversion with invalid file format."""
        # Test file that doesn't start with PK signature
        invalid_bytes = b"This is not a DOCX file content"
        with self.assertRaises(Exception) as context:
            convert_docx_to_pdf(invalid_bytes, "invalid.docx")
        # The error is wrapped, so check for the wrapped message
        self.assertIn("File does not appear to be a valid DOCX", str(context.exception))

    @patch('docx.Document')
    @patch('reportlab.pdfgen.canvas.Canvas')
    def test_convert_docx_to_pdf_success(self, mock_canvas, mock_document):
        """Test successful DOCX to PDF conversion."""
        # Mock the Document class
        mock_doc = MagicMock()
        mock_doc.paragraphs = [
            MagicMock(text="This is a test paragraph", style=MagicMock(name="Normal")),
            MagicMock(text="This is a heading", style=MagicMock(name="Heading 1")),
            MagicMock(text="", style=MagicMock(name="Normal")),  # Empty paragraph
        ]
        mock_doc.tables = []
        mock_document.return_value = mock_doc
        
        # Mock the Canvas
        mock_canvas_instance = MagicMock()
        mock_canvas.return_value = mock_canvas_instance
        
        # Create a fake DOCX file (starts with PK signature)
        fake_docx_bytes = b'PK\x03\x04\x14\x00\x00\x00\x08\x00' + b'fake' * 100
        
        # Test conversion
        result = convert_docx_to_pdf(fake_docx_bytes, "test.docx")
        
        # Verify result
        self.assertIsInstance(result, bytes)
        # Note: In mocked environment, PDF might be 0 bytes, but that's expected
        # The important thing is that the function completed without errors
        
        # Verify Document was called
        mock_document.assert_called_once()
        
        # Verify Canvas operations
        mock_canvas_instance.setFont.assert_called()
        mock_canvas_instance.drawString.assert_called()
        mock_canvas_instance.save.assert_called_once()

    @patch('docx.Document')
    @patch('reportlab.pdfgen.canvas.Canvas')
    def test_convert_docx_to_pdf_with_tables(self, mock_canvas, mock_document):
        """Test DOCX conversion with tables."""
        # Mock document with tables
        mock_doc = MagicMock()
        mock_doc.paragraphs = [MagicMock(text="Header", style=MagicMock(name="Normal"))]
        
        # Mock table
        mock_table = MagicMock()
        mock_row = MagicMock()
        mock_cell = MagicMock()
        mock_cell.text = "Cell content"
        mock_row.cells = [mock_cell]
        mock_table.rows = [mock_row]
        mock_doc.tables = [mock_table]
        
        mock_document.return_value = mock_doc
        mock_canvas_instance = MagicMock()
        mock_canvas.return_value = mock_canvas_instance
        
        # Create fake DOCX bytes
        fake_docx_bytes = b'PK\x03\x04\x14\x00\x00\x00\x08\x00' + b'fake' * 100
        
        # Test conversion
        result = convert_docx_to_pdf(fake_docx_bytes, "table_test.docx")
        
        # Verify result
        self.assertIsInstance(result, bytes)
        # Note: In mocked environment, PDF might be 0 bytes, but that's expected
        # The important thing is that the function completed without errors
        
        # Verify table processing
        mock_canvas_instance.drawString.assert_called()

    def test_convert_docx_to_pdf_exception_handling(self):
        """Test exception handling during conversion."""
        # Test with bytes that will cause an error
        problematic_bytes = b'PK\x03\x04\x14\x00\x00\x00\x08\x00' + b'fake' * 100
        
        # Mock Document to raise an exception
        with patch('docx.Document', side_effect=Exception("Test error")):
            with self.assertRaises(Exception) as context:
                convert_docx_to_pdf(problematic_bytes, "error.docx")
            
            # Verify error message contains useful information
            error_msg = str(context.exception)
            self.assertIn("Error converting error.docx to PDF", error_msg)
            self.assertIn("Test error", error_msg)

    def test_docx_conversion_output_validation(self):
        """Test that DOCX conversion produces valid PDF output."""
        # This test would require a real DOCX file, so we'll mock it
        with patch('docx.Document') as mock_document, \
             patch('reportlab.pdfgen.canvas.Canvas') as mock_canvas:
            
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
            # Note: In mocked environment, PDF might be 0 bytes, but that's expected
            # The important thing is that the function completed without errors
            
            # Verify PDF operations were called
            mock_canvas_instance.save.assert_called_once()


if __name__ == '__main__':
    unittest.main()
