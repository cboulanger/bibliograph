"""Reads the text of PDFs."""

import io
import logging
from pathlib import Path

from bibliograph.plugin_api import InvalidRequest
from pypdf import PdfReader, PdfWriter
from pypdf.errors import PyPdfError

LETTERS_OF_A_PAGE = 100
"""A page with less text on average is a scan, perhaps with a printed note about where it comes from"""

DAMAGED = (PyPdfError, ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError)
"""Damaged files cause all kinds of errors"""

# It warns about each small mistake in a file
logging.getLogger("pypdf").setLevel(logging.ERROR)


def parse_pages(text: str) -> tuple[int, int] | None:
    """The first and last page of a text such as "12-15" or "12", or None if it is empty."""
    if not text.strip():
        return None
    first, dash, last = (part.strip() for part in text.replace("–", "-").partition("-"))
    numbers = (first, last if dash else first)
    if not all(number.isascii() and number.isdecimal() and len(number) < 7 for number in numbers):
        raise InvalidRequest("Please enter the pages as in 12-15")
    start, end = map(int, numbers)
    if not 1 <= start <= end:
        raise InvalidRequest("Please enter the pages as in 12-15")
    return start, end


def read_pdf(content: bytes, pages: tuple[int, int] | None) -> tuple[str, bytes]:
    """The text of some pages, and a PDF with only these pages. The text is empty if the pages are scans.

    Raises:
        InvalidRequest: If this is no PDF, needs a password or has no such pages
    """
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted and not reader.decrypt(""):
            raise InvalidRequest("The PDF needs a password")
        start, end = pages or (1, len(reader.pages))
        if not reader.pages or start > len(reader.pages):
            raise InvalidRequest(f"The PDF has only {len(reader.pages)} pages")
        chosen = reader.pages[start - 1 : end]
        text = "\n\n".join(page.extract_text() for page in chosen)
        if len(text.strip()) >= LETTERS_OF_A_PAGE * len(chosen):
            return text, b""
        if not pages:
            return "", content
        writer = PdfWriter()
        for page in chosen:
            writer.add_page(page)
        target = io.BytesIO()
        writer.write(target)
        return "", target.getvalue()
    except DAMAGED as error:
        raise InvalidRequest("This file cannot be read as a PDF") from error


def read_pages(path: Path) -> list[str]:
    """The text of each page.

    Raises:
        InvalidRequest: If this is no PDF or needs a password
    """
    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(""):
            raise InvalidRequest("The PDF needs a password")
        return [page.extract_text() for page in reader.pages]
    except DAMAGED as error:
        raise InvalidRequest("This file cannot be read as a PDF") from error
