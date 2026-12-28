"""What plugins need to find out which publications cite each other.

- `CitationSources` adds services that know citations. The plugin that asks them compares the answers with the items of a
  library, and adds relations if the user wants it.
- `is_citation`, `cites` and `add_citation` work with citations as statements of items.
"""

import re
from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence
from enum import StrEnum
from urllib.parse import quote

from pydantic import BaseModel

from bibliograph.identifiers import doi_of, isbn_of
from bibliograph.library_api import SAME_RECORD, Iri, Item, ObjectKind, Qualifier, Schema, Statement

CITO = "http://purl.org/spar/cito/"
CITES = f"{CITO}cites"
OPENALEX = "https://openalex.org/"
SOURCE = "http://purl.org/dc/elements/1.1/source"
"""Predicate of a detail: where a citation is known from"""


class WorkId(StrEnum):
    """Kinds of identifiers of publications. Identifiers are written as `kind:value`, see `work_id`."""

    DOI = "doi"
    PMID = "pmid"
    ISBN = "isbn"
    WIKIDATA = "wikidata"
    OPENALEX = "openalex"
    """Many works in OpenAlex have no other identifier"""


_EXTRA = {"DOI": WorkId.DOI, "PMID": WorkId.PMID, "ISBN": WorkId.ISBN, "QID": WorkId.WIKIDATA}
"""Lines of the field `extra`, such as `PMID: 123`. Several extensions of Zotero write them"""
SHOWN_CREATORS = 3


def work_id(kind: WorkId, text: str) -> str | None:
    """The identifier of a publication in the one form in which it can be compared, or None if the text is none.

    A DOI is in lower case, an ISBN has 13 digits, an item of Wikidata is a number such as `Q42`, and a work in OpenAlex one
    such as `W42`.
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
            value = _number(text, "Q")
        case WorkId.OPENALEX:
            value = _number(text, "W")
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
        case WorkId.OPENALEX:
            return f"{OPENALEX}{value}"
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


def short_creators(families: Sequence[str]) -> str:
    """The first family names in one line, for `Work.creators`."""
    names = [name for each in families if (name := each.strip())]
    return ", ".join(names[:SHOWN_CREATORS]) + (" et al." if len(names) > SHOWN_CREATORS else "")


def is_citation(statement: Statement) -> bool:
    """Whether a statement says that the item cites something. In CiTO, `critiques` and all the others are citations too."""
    name = statement.predicate.removeprefix(CITO)
    # Terms for the opposite direction are `isCitedBy`, `isCritiquedBy` and so on
    is_term = name != statement.predicate and not (name.startswith("is") and "By" in name)
    return is_term and not statement.subject and statement.kind is not ObjectKind.TEXT


def cites(item: Item, objects: Iterable[str]) -> bool:
    """Whether an item has a relation that it cites one of these keys or addresses."""
    wanted = set(objects)
    return any(is_citation(each) and each.object in wanted for each in item.statements)


def add_citation(
    statements: Sequence[Statement],
    key: str,
    addresses: Sequence[str],
    source: str,
    source_kind: ObjectKind = ObjectKind.IRI,
) -> list[Statement]:
    """The statements of an item together with a citation.

    If the item cites the address of the publication already, and the publication is in the library now, the relation leads to
    its item from now on. Everything else that it says stays.

    Args:
        statements: Those that the item has
        key: The item that is cited. Empty if it is not in the library
        addresses: All addresses of the publication, the best one first
        source: Address of the evidence, or key of an attachment of the library. Empty: unknown
        source_kind: `ITEM` for an attachment
    """
    if any(is_citation(each) and each.object in {key, *(addresses if not key else ())} for each in statements):
        return list(statements)
    if key:
        moved = [
            each.model_copy(update={"kind": ObjectKind.ITEM, "object": key})
            if is_citation(each) and each.object in addresses
            else each
            for each in statements
        ]
        if moved != list(statements):
            return moved
    target = (ObjectKind.ITEM, key) if key else (ObjectKind.IRI, addresses[0])
    evidence = [Qualifier(predicate=SOURCE, kind=source_kind, object=source)] if source else []
    return [*statements, Statement(predicate=CITES, kind=target[0], object=target[1], qualifiers=evidence)]


def _number(text: str, letter: str) -> str:
    """A name such as `Q42`, also from the end of an address."""
    name = text.strip().rpartition("/")[2].upper()
    digits = name.removeprefix(letter)
    return name if digits != name and digits.isascii() and digits.isdecimal() else ""


def _long_isbn(isbn: str) -> str:
    if len(isbn) != 10:
        return isbn
    digits = f"978{isbn[:9]}"
    total = sum(int(digit) * (3 if place % 2 else 1) for place, digit in enumerate(digits))
    return f"{digits}{-total % 10}"


def ids_of(item: Item, schema: Schema) -> list[str]:
    """The identifiers of the publication that an item describes. A link to its record in OpenAlex is one too."""
    fields = item.fields
    found = [work_id(WorkId.DOI, fields.get("DOI", "")), work_id(WorkId.DOI, fields.get("url", ""))]
    found.append(work_id(WorkId.PMID, fields.get("PMID", "")))
    numbers = [fields.get("ISBN", "")]
    for line in fields.get("extra", "").splitlines():
        name, colon, value = line.partition(":")
        kind = _EXTRA.get(name.strip().upper()) if colon else None
        if kind is WorkId.ISBN:
            numbers.append(value)
        elif kind:
            found.append(work_id(kind, value))
    for statement in item.statements:
        is_record = statement.predicate == SAME_RECORD and not statement.subject
        if is_record and statement.object.startswith(OPENALEX):
            found.append(work_id(WorkId.OPENALEX, statement.object))
    # The ISBN of a chapter is that of the book
    if not schema.field_for(item.type, "publicationTitle"):
        for text in numbers:
            whole = work_id(WorkId.ISBN, text)
            found += [whole] if whole else [work_id(WorkId.ISBN, part) for part in re.split(r"[\s,;]", text)]
    return work_ids(found)
