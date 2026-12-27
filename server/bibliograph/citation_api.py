"""What plugins need to find out which publications cite each other.

- `CitationSources` adds services that know citations.

The plugin that asks them compares the answers with the items of a library, and adds relations if the user wants it.
"""

from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence
from enum import StrEnum
from urllib.parse import quote

from pydantic import BaseModel

from bibliograph.identifiers import doi_of, isbn_of
from bibliograph.library_api import Iri


class WorkId(StrEnum):
    """Kinds of identifiers of publications. Identifiers are written as `kind:value`, see `work_id`."""

    DOI = "doi"
    PMID = "pmid"
    ISBN = "isbn"
    WIKIDATA = "wikidata"


def work_id(kind: WorkId, text: str) -> str | None:
    """The identifier of a publication in the one form in which it can be compared, or None if the text is none.

    A DOI is in lower case, an ISBN has 13 digits, and an item of Wikidata is a number such as `Q42`.
    """
    match kind:
        case WorkId.DOI:
            value = (doi_of(text) or "").lower()
        case WorkId.ISBN:
            value = _long_isbn(isbn_of(text) or "")
        case WorkId.PMID:
            number = text.strip()
            value = number.lstrip("0") if number.isascii() and number.isdecimal() else ""
        case WorkId.WIKIDATA:
            name = text.strip().rpartition("/")[2].upper()
            number = name.removeprefix("Q")
            value = name if number != name and number.isascii() and number.isdecimal() else ""
    return f"{kind}:{value}" if value else None


def work_address(identifier: str) -> str:
    """The address that stands for a publication in the knowledge graph, or an empty text if there is none."""
    kind, _, value = identifier.partition(":")
    match kind:
        case WorkId.DOI:
            # Old DOIs contain characters such as `<`, which are not allowed in addresses
            return "https://doi.org/" + quote(value, safe="/:;()._-+,@!$&'*=~")
        case WorkId.PMID:
            return f"https://pubmed.ncbi.nlm.nih.gov/{value}/"
        case WorkId.WIKIDATA:
            return f"http://www.wikidata.org/entity/{value}"
    return ""


class Direction(StrEnum):
    """How a publication that was found is connected with the one that was asked for."""

    CITES = "cites"
    """The one asked for cites it"""
    CITED_BY = "cited_by"


class Work(BaseModel):
    """A publication, as far as a service knows it."""

    ids: list[str]
    """See `work_id`. Never empty, and always in the same order for the same publication"""
    title: str = ""
    creators: str = ""
    """In one line"""
    year: str = ""


class Citation(BaseModel):
    """One publication cites another one."""

    asked: int
    """Position of the publication that was asked for"""
    direction: Direction
    other: Work
    source: Iri
    """Address of the evidence, for example the entry in the index of the service"""


class FoundCitations(BaseModel):
    """What a service knows."""

    citations: list[Citation]
    problems: list[str] = []
    """What is missing, as messages for the user"""


class CitationSource(ABC):
    """A service that knows citations. The methods block, and raise `ServiceUnavailable` if the service does not answer."""

    id: str
    """Unique among all sources. In a plugin with one source, the ID of the plugin"""
    label: str
    """Name of the service"""
    batch_size: int = 1
    """How many publications can be asked for at once"""

    @abstractmethod
    def find(self, works: Sequence[Sequence[str]]) -> FoundCitations:
        """What the publications cite, and what cites them. The descriptions can be missing, see `describe`.

        Args:
            works: The identifiers of each publication, at most `batch_size`. Ignore the kinds that the service does not know
        """

    @abstractmethod
    def describe(self, works: Sequence[Work]) -> list[Work]:
        """The same publications with title, persons and year, as far as they are known. Called only for those that are shown."""


class CitationSources(ABC):
    """The services with citations that a plugin adds."""

    @abstractmethod
    def citation_sources(self) -> Sequence[CitationSource]:
        """All services. Called for each request."""


def work_ids(found: Iterable[str | None]) -> list[str]:
    """Identifiers without repetitions and without those that are none, in the order of `WorkId`."""
    kinds = [str(kind) for kind in WorkId]
    known = {each for each in found if each}
    return sorted(known, key=lambda each: (kinds.index(each.partition(":")[0]), each))


def _long_isbn(isbn: str) -> str:
    if len(isbn) != 10:
        return isbn
    digits = f"978{isbn[:9]}"
    total = sum(int(digit) * (3 if place % 2 else 1) for place, digit in enumerate(digits))
    return f"{digits}{-total % 10}"
