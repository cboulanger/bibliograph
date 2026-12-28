"""Catalogues as services with items to import."""

import unicodedata
from dataclasses import dataclass
from urllib.parse import quote

from bibliograph.plugin_api import (
    FoundItem,
    FoundPage,
    ItemSource,
    NotFound,
    ServiceUnavailable,
    WantedWork,
    WebService,
    isbn_of,
)
from sru_marc import Record, Sru, SruError, all_words

from . import marc, unimarc

MAX_NUMBER = 50
MAX_WORDS = 8
"""Words of a title or a search. More seldom change what is found, and the Library of Congress refuses addresses with more
than about 500 characters"""
LCCN = "lccn"
ARK = "ark"
WITHOUT_ACCENTS = "without accents"
PARTS = frozenset(
    (
        "bookSection",
        "conferencePaper",
        "dictionaryEntry",
        "encyclopediaArticle",
        "journalArticle",
        "magazineArticle",
        "newspaperArticle",
    )
)
"""Types that catalogues of libraries seldom have"""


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
    """Condition for an ISBN, with the placeholder `{isbn}`. `{other_isbn}` is the same one with 10 instead of 13 digits, or the
    other way round, for servers that do not convert them"""
    page: str = ""
    """Address of a page about a title, with the placeholder `{id}`"""
    record: str = ""
    """Condition for the number of a title, with the placeholder `{id}`"""
    title: str = ""
    """Condition for a word of the title, with the placeholder `{word}`"""
    author: str = ""
    """Condition for a word of a person's name, with the placeholder `{word}`"""
    number: str = ""
    """Which number the pages have in their address if it is not that of the catalogue: `LCCN`, the control number of the
    Library of Congress, or `ARK`, the last part of the permanent address"""
    letters: str = ""
    """`WITHOUT_ACCENTS` if the server finds nothing for words with accents and umlauts"""


class SruSource(ItemSource):
    """A catalogue."""

    def __init__(self, source_id: str, catalog: Catalog, web: WebService, suggested_place: int = 50):
        self.id = source_id
        self.label = catalog.name
        self.suggested_place = suggested_place
        # Without a page, a title has no address, and without a condition, nobody can fetch it
        self.has_records = bool(catalog.page and catalog.record)
        self._catalog = catalog
        self._sru = Sru(lambda parameters: web.get_bytes("", parameters), catalog.schema)

    def search(self, text: str, offset: int, limit: int) -> FoundPage:
        """All words have to occur."""
        return self._ask(self._query(text), offset, limit)

    def find_work(self, work: WantedWork, limit: int) -> FoundPage:
        """Asks for title and author separately if the catalogue has conditions for both."""
        if work.type in PARTS:
            return FoundPage(total=0, items=[])
        catalog = self._catalog
        title = self._words(catalog.title or catalog.words, work.main_title)
        author = self._words(catalog.author or catalog.words, work.author)
        if not title or not author:
            return FoundPage(total=0, items=[])
        return self._ask(f"{title} and {author}", 0, limit)

    def find(self, text: str, offset: int, limit: int) -> FoundPage:
        """Like `search`, but the reason why the server refuses is a `SruError`."""
        return self._find(self._query(text), offset, limit)

    def _ask(self, query: str, offset: int, limit: int) -> FoundPage:
        try:
            return self._find(query, offset, limit)
        except SruError as error:
            raise ServiceUnavailable(f"{self.label}: {error}") from error

    def _find(self, query: str, offset: int, limit: int) -> FoundPage:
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
        number = record.id
        if self._catalog.number == LCCN:
            number = "".join(record.text("010", "a").split())
        elif self._catalog.number == ARK:
            number = record.control("003").strip().rpartition("/")[2]
        page = self._page(number)
        convert = unimarc.convert if record.is_unimarc else marc.convert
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
            return self._catalog.isbn.replace("{isbn}", isbn).replace("{other_isbn}", _other_isbn(isbn))
        return self._words(self._catalog.words, text)

    def _words(self, condition: str, text: str) -> str:
        if self._catalog.letters == WITHOUT_ACCENTS:
            parts = unicodedata.normalize("NFKD", text.replace("ß", "ss"))
            text = "".join(part for part in parts if not unicodedata.combining(part))
        return all_words(condition, text, MAX_WORDS)


def _other_isbn(isbn: str) -> str:
    """An ISBN with 10 digits for one with 13, and the other way round. Nothing if there is none, as for those with 979."""
    if len(isbn) == 13:
        if not isbn.startswith("978"):
            return ""
        check = -sum(int(digit) * (10 - place) for place, digit in enumerate(isbn[3:12])) % 11
        return isbn[3:12] + ("X" if check == 10 else str(check))
    start = f"978{isbn[:9]}"
    return start + str(-sum(int(digit) * (1 + place % 2 * 2) for place, digit in enumerate(start)) % 10)
