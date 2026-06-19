import pytest
import tempfile
import os
from pathlib import Path
from unittest.mock import patch, MagicMock

# Import the parsers
from ingestion.parse_markdown import parse_markdown
from ingestion.parse_pdf import parse_pdf, _extract_with_pdfminer, _extract_with_ocr

def test_parse_markdown(tmp_path):
    """Test that the markdown parser correctly strips formatting but keeps structure."""
    md_content = """# CHAPTER I
PRELIMINARY

**1. Short title.** — (1) This is a test.
Some *italic* and **bold** text.
```
Code block should be kept but backticks removed.
```
---
"""
    # Create a temporary markdown file
    md_file = tmp_path / "test.md"
    md_file.write_text(md_content, encoding="utf-8")

    # Run the parser
    result = parse_markdown(str(md_file))

    # Assertions
    assert "CHAPTER I" in result
    assert "PRELIMINARY" in result
    assert "1. Short title. — (1) This is a test." in result
    assert "Some italic and bold text." in result
    assert "Code block should be kept but backticks removed." in result
    assert "```" not in result
    assert "---" not in result


@patch('ingestion.parse_pdf._extract_with_pdfminer')
@patch('ingestion.parse_pdf._extract_with_ocr')
def test_parse_pdf_text_based(mock_ocr, mock_pdfminer, tmp_path):
    """Test PDF parsing when pdfminer successfully extracts enough text."""
    # Create a dummy PDF file (doesn't need to be real since we mock extraction)
    pdf_file = tmp_path / "dummy.pdf"
    pdf_file.write_text("dummy content")

    # Setup mock to return a long string (> 100 chars)
    long_text = "This is a sufficiently long text extracted by pdfminer. " * 10
    mock_pdfminer.return_value = long_text

    result = parse_pdf(str(pdf_file))

    assert result == long_text
    mock_pdfminer.assert_called_once_with(str(pdf_file))
    mock_ocr.assert_not_called()


@patch('ingestion.parse_pdf._extract_with_pdfminer')
@patch('ingestion.parse_pdf._extract_with_ocr')
def test_parse_pdf_scanned(mock_ocr, mock_pdfminer, tmp_path):
    """Test PDF parsing fallback to OCR when pdfminer extracts very little text."""
    pdf_file = tmp_path / "dummy_scanned.pdf"
    pdf_file.write_text("dummy content")

    # Setup mock to return a short string (< 100 chars) indicating scanned PDF
    short_text = "Scanned PDF image only."
    mock_pdfminer.return_value = short_text

    # Setup mock OCR to return extracted text
    ocr_text = "Text extracted via EasyOCR fallback."
    mock_ocr.return_value = ocr_text

    result = parse_pdf(str(pdf_file))

    assert result == ocr_text
    mock_pdfminer.assert_called_once_with(str(pdf_file))
    mock_ocr.assert_called_once_with(str(pdf_file))

def test_parse_markdown_file_not_found():
    with pytest.raises(FileNotFoundError):
        parse_markdown("nonexistent_file.md")

def test_parse_pdf_file_not_found():
    with pytest.raises(FileNotFoundError):
        parse_pdf("nonexistent_file.pdf")
