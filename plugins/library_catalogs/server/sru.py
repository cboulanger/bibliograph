"""Catalogues as services with items to import."""

from dataclasses import dataclass
from urllib.parse import quote

from bibliograph.plugin_api import FoundItem, FoundPage, ItemSource, NotFound, ServiceUnavailable, WebService, isbn_of
from sru_marc import Record, Sru, SruError, all_words

from .marc import convert

MAX_NUMBER = 50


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
    record: str = ""
    """Condition for the number of a title, with the placeholder `{id}`"""


class SruSource(ItemSource):
    """A catalogue."""

    def __init__(self, source_id: str, catalog: Catalog, web: WebService):
        self.id = source_id
        self.label = catalog.name
        # Without a page, a title has no address, and without a condition, nobody can fetch it
        self.has_records = bool(catalog.page and catalog.record)
        self._catalog = catalog
        self._sru = Sru(lambda parameters: web.get_bytes("", parameters), catalog.schema)

    def search(self, text: str, offset: int, limit: int) -> FoundPage:
        """All words have to occur."""
        try:
            return self.find(text, offset, limit)
        except SruError as error:
            raise ServiceUnavailable(f"{self.label}: {error}") from error

    def find(self, text: str, offset: int, limit: int) -> FoundPage:
        """Like `search`, but the reason why the server refuses is a `SruError`."""
        query = self._query(text)
        if not query:
            return FoundPage(total=0, items=[])
        page = self._sru.search(query, start=offset + 1, limit=limit)
        return FoundPage(total=page.total, items=[self._found(record) for record in page.records])

    def record_address(self, text: str) -> str | None:
        """The page about a title."""
        number = self._number(text.strip())
        return self._page(number) if number else None

    def fetch(self, address: str) -> FoundItem:
        """The title that the page is about."""
        number = self._number(address)
        try:
            records = self._sru.search(self._catalog.record.replace("{id}", number), start=1, limit=1).records
        except SruError as error:
            raise ServiceUnavailable(f"{self.label}: {error}") from error
        if not number or not records:
            raise NotFound(f"{self.label} does not have this title any more")
        return self._found(records[0])

    def _found(self, record: Record) -> FoundItem:
        page = self._page(record.id)
        return FoundItem(
            id=record.id, item=convert(record, self.label), url=page, record=self.record_address(page) or ""
        )

    def _page(self, number: str) -> str:
        return self._catalog.page.replace("{id}", quote(number, safe="")) if number else ""

    def _number(self, address: str) -> str:
        """The number in the address of a page, or an empty text if it is not one of this catalogue."""
        before, _, after = self._catalog.page.partition("{id}")
        if not self.has_records or not address.startswith(before) or not address.endswith(after):
            return ""
        number = address[len(before) : len(address) - len(after)]
        # Anything else could change the query, or belong to other pages, such as those of the GND
        is_number = number.isascii() and number.replace("-", "").isalnum() and len(number) <= MAX_NUMBER
        return number if is_number else ""

    def _query(self, text: str) -> str:
        isbn = isbn_of(text)
        if isbn and self._catalog.isbn:
            return self._catalog.isbn.replace("{isbn}", isbn)
        return all_words(self._catalog.words, text)
