"""Connects Crossref, see https://www.crossref.org/documentation/retrieve-metadata/rest-api/."""

from collections.abc import Sequence
from urllib.parse import quote

from bibliograph.plugin_api import (
    Answer,
    FoundItem,
    FoundPage,
    ItemSource,
    ItemSources,
    NotFound,
    PluginSettings,
    SettingField,
    WebService,
    doi_of,
    isbn_of,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import Field

from .convert import Work, convert

ADDRESS = "https://api.crossref.org"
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

    def __init__(self, web: WebService, settings: PluginSettings):
        self._web = web
        self._settings = settings

    def search(self, text: str, offset: int, limit: int) -> FoundPage:
        """A DOI finds exactly this publication, an ISBN the book with its chapters."""
        parameters: dict[str, str | int] = {}
        email = self._settings.text("email")
        if email:
            parameters["mailto"] = email
        doi = doi_of(text)
        if doi:
            try:
                work = self._web.get(WorkAnswer, f"/works/{quote(doi, safe='')}", parameters).message
            except NotFound:
                return FoundPage(total=0, items=[])
            return FoundPage(total=1, items=[_found(work)] if offset == 0 else [])
        if offset + limit > MAX_OFFSET:
            return FoundPage(total=0, items=[])
        isbn = isbn_of(text)
        query = {"filter": f"isbn:{isbn}"} if isbn else {"query.bibliographic": text}
        found = self._web.get(WorksAnswer, "/works", {**parameters, **query, "rows": limit, "offset": offset}).message
        return FoundPage(total=min(found.total, MAX_OFFSET), items=[_found(work) for work in found.items])


def _found(work: Work) -> FoundItem:
    return FoundItem(id=work.DOI, item=convert(work), url=f"https://doi.org/{quote(work.DOI, safe='/')}")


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
