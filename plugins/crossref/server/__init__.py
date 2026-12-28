"""Connects Crossref, see https://www.crossref.org/documentation/retrieve-metadata/rest-api/."""

from collections.abc import Sequence
from urllib.parse import quote, unquote

from bibliograph.plugin_api import (
    Answer,
    FoundItem,
    FoundPage,
    ItemSource,
    ItemSources,
    NotFound,
    PluginSettings,
    SettingField,
    WantedWork,
    WebService,
    doi_of,
    isbn_of,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import Field

from .convert import Work, convert

ADDRESS = "https://api.crossref.org"
RECORDS = f"{ADDRESS}/works/"
MAX_OFFSET = 10_000
"""Crossref refuses higher ones"""


class Works(Answer):
    """A list of publications."""

    total: int = Field(alias="total-results")
    items: list[Work]


class WorksAnswer(Answer):
    """Answer to a search."""

    message: Works


class WorkAnswer(Answer):
    """Answer to the question for a DOI."""

    message: Work


class Crossref(ItemSource):
    """The service."""

    id = "crossref"
    label = "Crossref"
    has_records = True
    suggested_place = 90
    pace = 1.0
    """It is slow, and OpenAlex has most of its records"""

    def __init__(self, web: WebService, settings: PluginSettings):
        self._web = web
        self._settings = settings

    def search(self, text: str, offset: int, limit: int) -> FoundPage:
        """A DOI finds exactly this publication, an ISBN the book with its chapters."""
        doi = doi_of(text)
        if doi:
            try:
                found_item = self._work(doi)
            except NotFound:
                return FoundPage(total=0, items=[])
            return FoundPage(total=1, items=[found_item] if offset == 0 else [])
        if offset + limit > MAX_OFFSET:
            return FoundPage(total=0, items=[])
        isbn = isbn_of(text)
        query = {"filter": f"isbn:{isbn}"} if isbn else {"query.bibliographic": text}
        found = self._web.get(
            WorksAnswer, "/works", {**self._parameters(), **query, "rows": limit, "offset": offset}
        ).message
        return FoundPage(total=min(found.total, MAX_OFFSET), items=[_found(work) for work in found.items])

    def find_work(self, work: WantedWork, limit: int) -> FoundPage:
        """Crossref compares the whole text, so the year moves the right edition to the top and excludes nothing.

        It finds hundreds of thousands of works that share some word. All with this title are among the first ones, so these
        count as everything that was found. Otherwise no record would ever be certain.
        """
        items = self.search(" ".join(filter(None, [work.title, work.author, work.year])), 0, limit).items
        return FoundPage(total=len(items), items=items)

    def record_address(self, text: str) -> str | None:
        """The address at which Crossref itself supplies its data, not that of the DOI, which leads to the publisher."""
        before, start, encoded = text.strip().partition(RECORDS)
        doi = doi_of(unquote(encoded)) if start and not before else None
        return _address(doi) if doi else None

    def fetch(self, address: str) -> FoundItem:
        """What Crossref knows about the DOI in the address."""
        return self._work(unquote(address.removeprefix(RECORDS)))

    def _work(self, doi: str) -> FoundItem:
        return _found(self._web.get(WorkAnswer, f"/works/{quote(doi, safe='')}", self._parameters()).message)

    def _parameters(self) -> dict[str, str | int]:
        email = self._settings.text("email")
        return {"mailto": email} if email else {}


def _address(doi: str) -> str:
    # Capital letters make no difference in a DOI
    return RECORDS + quote(doi.lower(), safe="/")


def _found(work: Work) -> FoundItem:
    page = f"https://doi.org/{quote(work.DOI, safe='/')}"
    return FoundItem(id=work.DOI, item=convert(work), url=page, record=_address(work.DOI))


class Plugin(BasePlugin, ItemSources):
    """The server side of the plugin. It has no client side."""

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """The address with which the installation introduces itself."""
        self._settings = PluginSettings(
            self.context.plugin_id,
            self.context.settings,
            [
                SettingField(
                    id="email",
                    labels={"en": "Email address", "de": "E-Mail-Adresse"},
                    help={
                        "en": "Optional. It is sent to Crossref with each search. In return, Crossref allows more requests, and can write to you if there is a problem.",
                        "de": "Optional. Sie wird bei jeder Suche an Crossref gesendet. Dafür erlaubt Crossref mehr Anfragen und kann Ihnen schreiben, wenn es ein Problem gibt.",
                    },
                )
            ],
        )
        return self._settings

    @provides(ItemSources)
    def item_sources(self) -> ItemSources:
        """The plugin `sources` asks for them."""
        self._crossref = Crossref(self.context.web("Crossref", ADDRESS), self._settings)
        return self

    def sources(self) -> Sequence[ItemSource]:
        """Only one."""
        return (self._crossref,)
