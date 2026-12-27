"""Connects OpenAlex, see https://developers.openalex.org."""

from collections.abc import Sequence

from bibliograph.plugin_api import (
    Answer,
    FoundItem,
    FoundPage,
    ItemSource,
    ItemSources,
    PluginContext,
    SecretScope,
    SecretService,
    WebService,
    doi_of,
    on_start,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin

from .convert import Work, convert

ADDRESS = "https://api.openalex.org"
KEY = "api-key"
MAX_FOUND = 10_000
"""OpenAlex lets us look at no more"""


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
        key = self._context.secrets.find(KEY, None)
        if key:
            parameters["api_key"] = key
        works = self._web.get(Works, "/works", parameters)
        return FoundPage(
            total=min(works.meta.count, MAX_FOUND),
            items=[FoundItem(id=work.id, item=convert(work), url=work.id) for work in works.results],
        )


class Plugin(BasePlugin, ItemSources):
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
