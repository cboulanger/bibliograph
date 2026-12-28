"""Checks PDFs before a service reads them."""

import logging
from pathlib import Path

from bibliograph.plugin_api import InvalidRequest, NoTextLayer
from ocr_kit.text_quality import analyze_text_layer
from pypdf import PdfReader
from pypdf.errors import PyPdfError

MAX_SIZE = 50_000_000
"""Bytes"""
LETTERS_OF_A_PAGE = 100
"""A document with less text on average is a scan, perhaps with a printed note about where it comes from"""

# It warns about each small mistake in a file
logging.getLogger("pypdf").setLevel(logging.ERROR)


def check_pdf(path: Path, needs_text: bool) -> None:
    """Refuse a file that a service cannot read.

    Args:
        path: The file
        needs_text: Whether the service cannot read images of text

    Raises:
        InvalidRequest: If this is no PDF, is too large or needs a password
        NoTextLayer: If it contains only images, and the service needs text
    """
    if path.stat().st_size > MAX_SIZE:
        raise InvalidRequest(f"The PDF is too large. It can have at most {MAX_SIZE // 1_000_000} MB")
    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(""):
            raise InvalidRequest("The PDF needs a password")
        missing = LETTERS_OF_A_PAGE * len(reader.pages)
        if not needs_text and missing:
            return
        for page in reader.pages:
            missing -= len(page.extract_text().strip())
            if missing <= 0:
                return
    except (PyPdfError, OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError) as error:
        # Damaged files cause all kinds of errors
        raise InvalidRequest("This file cannot be read as a PDF") from error
    raise NoTextLayer("The PDF contains images instead of text. Please recognize the text first")


def describe_damage(path: Path) -> str:
    """A warning if the text of a PDF is damaged, so that references can be missing, or an empty text. This reads the whole file."""
    try:
        report = analyze_text_layer(path)
    except Exception:  # noqa: BLE001 - the service has read the file, so this is no reason to fail
        return ""
    if report.status != "poor":
        return ""
    reasons = " ".join(report.reasons)
    return f"References can be missing or wrong, because the text of the PDF is damaged. You can recognize it again. {reasons}"
