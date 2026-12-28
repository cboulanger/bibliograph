"""What plugins need to find the references in the PDF of a publication.

- `ReferenceExtractors` adds services that read PDFs. The plugin `reference_extraction` offers them in a menu, runs them as jobs
  and keeps what they find.
- `KeptReferences` tells other plugins what was found, for example for the lists of citations.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel

from bibliograph.access import User
from bibliograph.errors import InvalidRequest
from bibliograph.events import Event
from bibliograph.library_api import ItemChange


class NoTextLayer(InvalidRequest):
    """A PDF contains images instead of text. The client can offer to recognize the text."""

    code = "no_text_layer"


# Services


class ExtractedReference(BaseModel):
    """A reference as a service has found it."""

    item: ItemChange
    """With the general names of Zotero's fields, see `adapt`. It has a type, and no key"""
    text: str = ""
    """As printed, so that the user can compare"""
    place: str = ""
    """Where it is cited, for example the number of the footnote"""


class ExtractedReferences(BaseModel):
    """What a service has found."""

    references: list[ExtractedReference]
    """In the order of the document"""
    problems: list[str] = []
    """Messages for the user"""


class Extraction(ABC):
    """One run, for one user and one library."""

    @abstractmethod
    def run(self, pdf: Path, progress: Callable[[int, int], None]) -> ExtractedReferences:
        """Read a PDF. This can block for minutes.

        Args:
            pdf: The file. It is deleted afterwards
            progress: Tells how much of how much is done. Call it again and again, because it raises an error if the user has
                cancelled the job. Let this error pass
        """


class ReferenceExtractor(ABC):
    """A service that finds references in PDFs."""

    id: str
    """Unique among all services. It is the ID of the plugin, or starts with it and a hyphen"""
    label: str
    """Name in the menu"""
    description: dict[str, str] = {}
    """When to use it, by language"""
    needs_text: bool = True
    """Whether it cannot read PDFs that contain images instead of text"""

    def is_offered(self, user: User, library: str) -> bool:
        """Whether this user can use it for this library."""
        return True

    @abstractmethod
    def prepare(self, user: User, library: str) -> Extraction:
        """Get ready for a PDF. This is called while the user waits, so it can ask for a missing key or refuse."""


class ReferenceExtractors(ABC):
    """The services that a plugin adds."""

    @abstractmethod
    def extractors(self) -> Sequence[ReferenceExtractor]:
        """All services. Called for each request, because settings can change, so it must not block."""


class ExtractorsChanged(Event):
    """Emit it when `ReferenceExtractors` offers other services than before, for example after a change of the settings."""


# What was found


class ReferenceState(StrEnum):
    """What the library knows about a reference."""

    LINKED = "linked"
    """The citing item has a relation to it"""
    KNOWN = "known"
    """The publication is in the library, but the citing item has no relation to it"""
    SIMILAR = "similar"
    """There is an item with the same title, year and first author"""
    UNKNOWN = "unknown"


class RecordState(StrEnum):
    """What databases know about a reference, see `RecordFinder`."""

    OPEN = ""
    """Not all databases were asked yet"""
    FOUND = "found"
    """The reference has the data of a record"""
    SUGGESTED = "suggested"
    """Records could be right, and a user has to decide"""
    MISSING = "missing"
    """No database has it"""
    UNSEARCHABLE = "unsearchable"
    """Too little is known about it"""


class KeptReference(BaseModel):
    """A reference that was found in the PDF of an item."""

    id: int
    state: ReferenceState
    key: str = ""
    """The item of the library that it is, or with `SIMILAR` could be"""
    addresses: list[str] = []
    """What stands for the publication in the knowledge graph"""
    creators: str = ""
    """In one line"""
    year: str = ""
    title: str = ""
    text: str = ""
    """As printed"""
    places: list[str] = []
    """Where it is cited"""
    service: str = ""
    """Name of the service that has found it"""
    found: str = ""
    """Date and time, in ISO 8601"""
    record: RecordState = RecordState.OPEN
    database: str = ""
    """Name of the database that has the record"""
    record_page: str = ""
    """Page about the record"""


class KeptReferences(ABC):
    """Knows the references that were found. The caller has checked that the user can see the library."""

    @abstractmethod
    def cited_by(self, user: User, library: str, key: str) -> list[KeptReference]:
        """What was found in the PDFs of an item."""

    @abstractmethod
    def citing(self, user: User, library: str, key: str) -> list[tuple[str, str]]:
        """The items in whose PDFs this item was found, as library and key. Only in libraries that the user can open."""
