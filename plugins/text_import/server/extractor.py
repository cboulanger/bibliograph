"""Finds the references in the PDF of an item, for the plugin `reference_extraction`."""

from collections.abc import Callable, Sequence
from pathlib import Path
from threading import Event

from bibliograph.plugin_api import (
    ExtractedReference,
    ExtractedReferences,
    Extraction,
    Inference,
    InvalidRequest,
    LanguageModel,
    ReferenceExtractor,
    User,
)

from .pdf import read_pages
from .reading import TYPES, read, split

MAX_TEXT = 200_000
"""Letters. This is a long book chapter, and about 130 requests"""
PURPOSE = "text_import"
"""For the statistics about language models"""
BEFORE = 100
AFTER = 200
"""So many letters around a title are shown to the user"""


class Reading(Extraction):
    """One run with a model."""

    def __init__(self, model: LanguageModel):
        self._model = model

    def run(self, pdf: Path, progress: Callable[[int, int], None]) -> ExtractedReferences:
        """Ask the model about each part of the text."""
        pages = read_pages(pdf)
        text = "\n\n".join(pages)
        if len(text) > MAX_TEXT:
            raise InvalidRequest(
                "The PDF is too long for a language model. In the menu 'Import', 'From text or a PDF' lets you choose the pages"
            )
        parts = list(split(text))
        stopped = Event()

        def report(done: int) -> None:
            try:
                progress(done, len(parts))
            except BaseException:
                stopped.set()  # Otherwise all other parts are sent too
                raise

        found = read(self._model, parts, TYPES, report, stopped)
        index = Printed(pages)
        references = []
        for item in found.items:
            page, printed = index.find(item.fields["title"])
            references.append(ExtractedReference(item=item, text=printed, place=f"p. {page}" if page else ""))
        problems = found.problems if references else [*found.problems, "No references were found"]
        return ExtractedReferences(references=references, problems=problems)


class Extractor(ReferenceExtractor):
    """The language model that the user has chosen."""

    id = "text_import"
    label = "Language model"
    description = {
        "en": "For bibliographies and footnotes in any form. The text of the PDF is sent to the provider of the model that you have chosen in the settings.",
        "de": "Für Literaturverzeichnisse und Fußnoten in jeder Form. Der Text des PDFs wird an den Anbieter des Modells geschickt, das Sie in den Einstellungen gewählt haben.",
    }

    def __init__(self, inference: Inference):
        self._inference = inference

    def is_offered(self, user: User, library: str) -> bool:
        """Only where an administrator allows language models."""
        return self._inference.is_allowed(library)

    def prepare(self, user: User, library: str) -> Extraction:
        """Find the model. This can ask the user for a key."""
        return Reading(self._inference.model(user, library, PURPOSE))


class Printed:
    """Finds titles in the text of a PDF, so that the user can compare what the model says with what is printed."""

    def __init__(self, pages: Sequence[str]):
        self._pages = pages
        self._indexes: list[tuple[str, list[int]]] = []
        for page in pages:
            # Only letters and digits, because titles are printed with line breaks and hyphens
            places = [place for place, letter in enumerate(page) if letter.isalnum()]
            # One letter can become two in lower case
            folded = [(each, place) for place in places for each in page[place].casefold()]
            self._indexes.append(("".join(each for each, _ in folded), [place for _, place in folded]))

    def find(self, title: str) -> tuple[int, str]:
        """The number of the first page with this title, counted from 1, and the text around it. 0 if it is nowhere."""
        wanted = "".join(filter(str.isalnum, title.casefold()))
        for number, (letters, places) in enumerate(self._indexes, 1):
            start = letters.find(wanted) if wanted else -1
            if start >= 0:
                page = self._pages[number - 1]
                begin, end = places[start] - BEFORE, places[start + len(wanted) - 1] + AFTER
                around = " ".join(page[max(begin, 0) : end].split())
                return number, f"{'… ' if begin > 0 else ''}{around}{' …' if end < len(page) else ''}"
        return 0, ""
