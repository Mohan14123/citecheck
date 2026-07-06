"""
PDF Parser for Legislative Intelligence Platform.

Primary ingestion path — extracts raw text from PDF files using:
  1. pdfminer.six for text-based PDFs
  2. EasyOCR + pdf2image fallback for scanned PDFs

Usage:
    from ingestion.parse_pdf import parse_pdf
    raw_text = parse_pdf("data/companies_act_2013.pdf")
"""

import logging
from pathlib import Path

from pdfminer.high_level import extract_text as pdfminer_extract

logger = logging.getLogger(__name__)


def _extract_with_pdfminer(pdf_path: str) -> str:
    """Extract text from a text-based PDF using pdfminer.six."""
    try:
        text = pdfminer_extract(pdf_path)
        return text.strip()
    except Exception as e:
        logger.warning(f"pdfminer extraction failed for {pdf_path}: {e}")
        return ""


def _extract_with_ocr(pdf_path: str) -> str:
    """
    Fallback: extract text from a scanned PDF using EasyOCR + pdf2image.
    Converts each page to an image, then runs OCR.
    """
    try:
        from pdf2image import convert_from_path
        import easyocr

        logger.info(f"Falling back to OCR for {pdf_path}")

        # Convert PDF pages to images
        images = convert_from_path(pdf_path, dpi=300)

        # Initialize EasyOCR reader (English)
        reader = easyocr.Reader(["en"], gpu=False)

        all_text = []
        for page_num, image in enumerate(images, start=1):
            logger.info(f"  OCR processing page {page_num}/{len(images)}")
            # EasyOCR expects numpy array or file path
            import numpy as np

            image_np = np.array(image)
            results = reader.readtext(image_np, detail=0, paragraph=True)
            page_text = "\n".join(results)
            all_text.append(f"\n--- PAGE {page_num} ---\n{page_text}")

        return "\n".join(all_text).strip()

    except Exception as e:
        logger.error(f"OCR extraction failed for {pdf_path}: {e}")
        return ""


def parse_pdf(path: str) -> str:
    """
    Parse a PDF file and return raw text.

    Strategy:
      1. Try pdfminer.six (fast, for text-based PDFs)
      2. If pdfminer returns <100 chars, fall back to EasyOCR (for scanned PDFs)

    Args:
        path: Path to the PDF file.

    Returns:
        Raw text extracted from the PDF with page markers preserved.

    Raises:
        FileNotFoundError: If the PDF file does not exist.
    """
    pdf_path = Path(path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found: {path}")

    if not pdf_path.suffix.lower() == ".pdf":
        raise ValueError(f"Expected a .pdf file, got: {pdf_path.suffix}")

    logger.info(f"Parsing PDF: {path}")

    # Stage 1: Try pdfminer.six
    text = _extract_with_pdfminer(str(pdf_path))

    # Stage 2: Fallback to OCR if pdfminer returned too little text
    if len(text) < 100:
        logger.warning(
            f"pdfminer returned only {len(text)} chars — likely a scanned PDF. "
            f"Falling back to OCR."
        )
        text = _extract_with_ocr(str(pdf_path))

    if not text:
        logger.error(f"No text extracted from {path} via any method.")
        return ""

    logger.info(
        f"Extracted {len(text)} characters from {pdf_path.name} "
        f"({len(text.splitlines())} lines)"
    )

    return text


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python parse_pdf.py <path_to_pdf>")
        sys.exit(1)

    logging.basicConfig(level=logging.INFO)
    result = parse_pdf(sys.argv[1])
    print(f"\n--- Extracted {len(result)} characters ---")
    print(result[:2000])
