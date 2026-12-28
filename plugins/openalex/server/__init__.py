"""Connects OpenAlex, see https://developers.openalex.org."""

from collections.abc import Sequence

from bibliograph.plugin_api import (
    Answer,
    CitationSource,
    CitationSources,
    FoundItem,
    FoundPage,
    ItemSource,
    ItemSources,
    PluginContext,
    SecretScope,
    SecretService,
    WantedWork,
    WebService,
    doi_of,
    on_start,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin

from .citations import OpenAlexCitations
from .convert import Work, convert

ADDRESS = "https://api.openalex.org"
RECORDS = "https://openalex.org/"
KEY = "api-key"
MAX_FOUND = 10_000
"""OpenAlex lets us look at no more"""
MEANINGFUL = str.maketrans(dict.fromkeys(',|&!-+?*:"()~', " "))
"""Characters that would change a condition"""


class Meta(Answer):
    """How many were found."""

    count: int


class Works(Answer):
    """Answer to a search."""

    meta: Meta
    results: list[Work]


class OpenAlex(ItemSource):
    """The service."""

    id = "openalex"
    label = "OpenAlex"
    has_records = True
    suggested_place = 10

    def __init__(self, web: WebService, context: PluginContext):
        self._web = web
        self._context = context

    def search(self, text: str, offset: int, limit: int) -> FoundPage:
        """A DOI finds exactly this publication."""
        if offset + limit > MAX_FOUND:
            return FoundPage(total=0, items=[])
        parameters: dict[str, str | int] = {"per_page": limit, "page": offset // limit + 1}
        doi = doi_of(text)
        if doi:
            # A comma would start another condition, and a vertical bar another value
            if "," in doi or "|" in doi:
                return FoundPage(total=0, items=[])
            parameters["filter"] = f"doi:{doi}"
        else:
            parameters["search"] = text
        return self._works(parameters)

    def find_work(self, work: WantedWork, limit: int) -> FoundPage:
        """Asks for title and author separately. `search` finds nothing if the words are in different fields."""
        title, author = (" ".join(text.translate(MEANINGFUL).split()) for text in (work.main_title, work.author))
        if not title or not author:
            return FoundPage(total=0, items=[])
        conditions = f"title.search:{title},raw_author_name.search:{author}"
        return self._works({"per_page": limit, "filter": conditions})

    def _works(self, parameters: dict[str, str | int]) -> FoundPage:
        works = self._web.get(Works, "/works", parameters | _key(self._context))
        return FoundPage(
            total=min(works.meta.count, MAX_FOUND),
            items=[_found(work) for work in works.results],
        )

    def record_address(self, text: str) -> str | None:
        """The address of a work, such as `https://openalex.org/W1`."""
        address, _, number = text.strip().rpartition("/")
        digits = number.upper().removeprefix("W")
        is_work = digits != number.upper() and digits.isascii() and digits.isdecimal()
        return f"{RECORDS}W{digits}" if is_work and f"{address}/" in (RECORDS, f"{RECORDS}works/") else None

    def fetch(self, address: str) -> FoundItem:
        """The work. OpenAlex forwards the number of one that was joined with another."""
        return _found(self._web.get(Work, f"/works/{address.removeprefix(RECORDS)}", _key(self._context)))


def _key(context: PluginContext) -> dict[str, str | int]:
    key = context.secrets.find(KEY, None)
    return {"api_key": key} if key else {}


def _found(work: Work) -> FoundItem:
    return FoundItem(id=work.id, item=convert(work), url=work.id, record=work.id)


class Plugin(BasePlugin, ItemSources, CitationSources):
    """The server side of the plugin. It has no client side."""

    @on_start
    def register_key(self) -> None:
        """OpenAlex also works without a key, but allows fewer searches then."""
        self.context.secrets.register(
            SecretService(
                KEY,
                {"en": "OpenAlex"},
                SecretScope.INSTALLATION,
                description={
                    "en": "Optional. A free key allows ten times as many searches each day.",
                    "de": "Optional. Ein kostenloser Schlüssel erlaubt zehnmal so viele Suchen am Tag.",
                },
                help_url="https://openalex.org/settings/api",
            )
        )

    @provides(ItemSources)
    def item_sources(self) -> ItemSources:
        """The plugin `sources` asks for them."""
        self._openalex = OpenAlex(self.context.web("OpenAlex", ADDRESS), self.context)
        return self

    def sources(self) -> Sequence[ItemSource]:
        """Only one."""
        return (self._openalex,)

    @provides(CitationSources)
    def citations(self) -> CitationSources:
        """The plugin `citation_data` asks for them if it is switched on."""
        self._citations = OpenAlexCitations(self.context.web("OpenAlex", ADDRESS), lambda: _key(self.context))
        return self

    def citation_sources(self) -> Sequence[CitationSource]:
        """Only one."""
        return (self._citations,)
