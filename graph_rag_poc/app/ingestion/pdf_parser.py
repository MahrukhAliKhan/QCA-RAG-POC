"""Extract text from a PDF file using pdfminer.six"""
#Import the necessary libraries
import logging
from pathlib import Path
from typing import Union 
from pdfminer.high_level import extract_pages #pdfminer.six is a library for extracting text from PDF files
from pdfminer.layout import LTTextContainer 

#Set up the logger
logger = logging.getLogger(__name__)

#Define the function to clean the text from a single page
def _clean_page_text(text: str) -> str:
    """
    Normalize whitespace on a single page while preserving paragraph breaks.
    """
    lines = [line.strip() for line in text.splitlines()]
    cleaned_lines = []
    previous_blank = False
    for line in lines:
        if not line:
            if not previous_blank:
                cleaned_lines.append("")
            previous_blank = True
        else:
            cleaned_lines.append(" ".join(line.split()))
            previous_blank = False
    return "\n".join(cleaned_lines).strip()

#Define the function to extract the text from a PDF file
def extract_text_from_pdf(pdf_path: Union[str, Path]) -> str:
    """
    Extract raw text from a PDF using pdfminer.six.

    - Preserves page order
    - Cleans excessive whitespace
    - Returns full document text as a single string
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    logger.info("Parsing PDF file: %s", pdf_path)
    pages = []
    try:
        for page_index, page_layout in enumerate(extract_pages(pdf_path.as_posix()), start=1):
            page_text_parts = []
            for element in page_layout:
                if isinstance(element, LTTextContainer):
                    page_text_parts.append(element.get_text())
            raw_text = "\n".join(page_text_parts)
            cleaned = _clean_page_text(raw_text)
            if cleaned:
                pages.append(cleaned)
            logger.debug("Extracted text from page %s (chars=%s)", page_index, len(cleaned))
    except Exception as exc:
        logger.exception("Failed to parse PDF: %s", pdf_path)
        raise exc

    full_text = "\n\n".join(pages).strip()
    logger.info("Completed PDF parsing. Total length: %s characters", len(full_text))
    return full_text
