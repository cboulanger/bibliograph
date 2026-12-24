"""Search with SRU, see https://www.loc.gov/standards/sru/."""

from collections.abc import Iterator
from dataclasses import dataclass
from urllib.parse import quote
from xml.etree import ElementTree

from bibliograph.plugin_api import FoundItem, FoundPage, ItemSource, ServiceUnavailable, WebService, isbn_of

from .marc import Record, convert

VERSION = "1.1"


@dataclass(frozen=True)
class Catalog:
    """How to search in a catalogue."""

    name: str
    address: str
    schema: str
    """Name of the format in which the server supplies MARC 21"""
    words: str
    """Condition for one word, with the placeholder `{word}`"""
    isbn: str = ""
    """Condition for an ISBN, with the placeholder `{isbn}`"""
    page: str = ""
    """Address of a page about a title, with the placeholder `{id}`"""


class SruSource(ItemSource):
    """A catalogue."""

    def __init__(self, source_id: str, catalog: Catalog, web: WebService):
        self.id = source_id
        self.label = catalog.name
        self._catalog = catalog
        self._web = web

    def search(self, text: str, offset: int, limit: int) -> FoundPage:
        """All words have to occur."""
        query = self._query(text)
        if not query:
            return FoundPage(total=0, items=[])
        content = self._web.get_bytes(
            "",
            {
                "version": VERSION,
                "operation": "searchRetrieve",
                "query": query,
                "startRecord": offset + 1,
                "maximumRecords": limit,
                "recordSchema": self._catalog.schema,
            },
        )
        try:
            root = ElementTree.fromstring(content)
        except ElementTree.ParseError as error:
            raise ServiceUnavailable(f"The answer of {self.label} cannot be read") from error
        problem = next(
            (element.text for element in _find(root, "diagnostic") for element in _find(element, "message")), ""
        )
        total = next((element.text for element in _find(root, "numberOfRecords")), None)
        if total is None or not total.strip().isdecimal():
            raise ServiceUnavailable(f"{self.label} refuses the search. {problem or ''}".strip())
        records = [Record(element) for data in _find(root, "recordData") for element in _find(data, "record")]
        items = [
            FoundItem(
                id=record.id,
                item=convert(record, self.label),
                url=self._catalog.page.replace("{id}", quote(record.id, safe="")) if record.id else "",
            )
            for record in records
        ]
        return FoundPage(total=int(total), items=items)

    def _query(self, text: str) -> str:
        isbn = isbn_of(text)
        if isbn and self._catalog.isbn:
            return self._catalog.isbn.replace("{isbn}", isbn)
        # Without the characters that have a meaning in the query
        words = "".join(" " if character in '"\\*?^' else character for character in text).split()
        words = [word for word in words if any(character.isalnum() for character in word)]
        return " and ".join(self._catalog.words.replace("{word}", word) for word in words)


def _find(element: ElementTree.Element, name: str) -> Iterator[ElementTree.Element]:
    """All elements with a name below another one, whatever their namespace is."""
    return (child for child in element.iter() if child is not element and child.tag.rpartition("}")[2] == name)
