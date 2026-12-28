"""An extraction service for tests. The text of the PDF says what it finds, see the README."""

import time
from collections.abc import Callable, Sequence
from pathlib import Path

from bibliograph.plugin_api import (
    Creator,
    ExtractedReference,
    ExtractedReferences,
    Extraction,
    ItemChange,
    ReferenceExtractor,
    ReferenceExtractors,
    User,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pypdf import PdfReader

PARTS = 5
LONGEST_WAIT = 30.0
"""Seconds"""


class Reading(Extraction):
    """One run."""

    def run(self, pdf: Path, progress: Callable[[int, int], None]) -> ExtractedReferences:
        """Read the text."""
        text = " ".join(page.extract_text() for page in PdfReader(pdf).pages).replace("\n", " ")
        start = time.monotonic()
        while "WAIT" in text and time.monotonic() - start < LONGEST_WAIT:
            progress(1, 2)
            time.sleep(0.05)
        _, *entries = text.split("##")
        problems = [] if entries else ["No references were found"]
        return ExtractedReferences(references=[_reference(entry) for entry in entries], problems=problems)


class Extractor(ReferenceExtractor):
    """The service."""

    id = "simulated_extractor"
    label = "Simulated service"
    description = {"en": "For tests", "de": "Für Tests"}

    def prepare(self, user: User, library: str) -> Extraction:
        """Nothing is needed."""
        return Reading()


class Plugin(BasePlugin, ReferenceExtractors):
    """The server side of the plugin."""

    @provides(ReferenceExtractors)
    def service(self) -> ReferenceExtractors:
        """The plugin itself."""
        return self

    def extractors(self) -> Sequence[ReferenceExtractor]:
        """One service."""
        return (Extractor(),)


def _reference(entry: str) -> ExtractedReference:
    parts = [part.strip() for part in entry.split("|")]
    family, year, title, doi, place = (parts + [""] * PARTS)[:PARTS]
    fields = {name: value for name, value in (("title", title), ("date", year), ("DOI", doi)) if value}
    creators = [Creator(role="author", family=family)] if family else []
    item = ItemChange(type="journalArticle" if doi else "book", fields=fields, creators=creators)
    return ExtractedReference(item=item, text=f"{family}, {title} ({year})", place=place)
