"""Catalogues as services with items to import."""

from dataclasses import dataclass
from urllib.parse import quote

from bibliograph.plugin_api import FoundItem, FoundPage, ItemSource, ServiceUnavailable, WebService, isbn_of
from sru_marc import Sru, SruError, all_words

from .marc import convert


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
        items = [
            FoundItem(
                id=record.id,
                item=convert(record, self.label),
                url=self._catalog.page.replace("{id}", quote(record.id, safe="")) if record.id else "",
            )
            for record in page.records
        ]
        return FoundPage(total=page.total, items=items)

    def _query(self, text: str) -> str:
        isbn = isbn_of(text)
        if isbn and self._catalog.isbn:
            return self._catalog.isbn.replace("{isbn}", isbn)
        return all_words(self._catalog.words, text)
