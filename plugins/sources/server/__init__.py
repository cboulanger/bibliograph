"""Search in other services, and import of what was found. Plugins connect the services with `ItemSources`."""

from bibliograph.plugin_api import (
    SAME_RECORD,
    CurrentUser,
    FoundItem,
    InvalidRequest,
    ItemChange,
    ItemSource,
    ItemSources,
    LibraryStore,
    ObjectKind,
    Permission,
    ServiceUnavailable,
    Statement,
    Status,
    adapt,
    get,
    post,
    title_of,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field, ValidationError

MAX_PAGE = 100


class SourceInfo(BaseModel):
    """A service in which users can search."""

    id: str
    label: str


class Found(FoundItem):
    """An item with what the table shows of it."""

    title: str
    creators: str
    year: str
    publication: str


class Page(BaseModel):
    """A part of what was found."""

    total: int
    items: list[Found]


class Import(BaseModel):
    """Items to add to a library, as the search has returned them."""

    items: list[ItemChange] = Field(min_length=1, max_length=MAX_PAGE)
    folder: str | None = None


class Imported(BaseModel):
    """What has happened."""

    keys: list[str]
    """Keys of the new items"""
    problems: list[str]
    """What could not be stored, as messages for the user"""


class Plugin(BasePlugin):
    """The server side of the plugin."""

    def _sources(self) -> dict[str, ItemSource]:
        return {source.id: source for plugin in self.context.services(ItemSources) for source in plugin.sources()}

    @get("/sources")
    def list_sources(self) -> list[SourceInfo]:
        """All services, sorted by name."""
        sources = sorted(self._sources().values(), key=lambda source: source.label.casefold())
        return [SourceInfo(id=source.id, label=source.label) for source in sources]

    @get("/sources/{source}/items")
    def search(self, source: str, text: str, offset: int = 0, limit: int = 20) -> Page:
        """Search in a service."""
        used = self._sources().get(source)
        if used is None:
            raise InvalidRequest(f"There is no service '{source}'")
        if not text.strip() or len(text) > 1000:
            raise InvalidRequest("Please enter what to search for")
        if offset < 0 or not 1 <= limit <= MAX_PAGE:
            raise InvalidRequest(f"A page has at most {MAX_PAGE} items")
        try:
            page = used.search(" ".join(text.split()), offset, limit)
        except ValidationError as error:
            raise ServiceUnavailable(f"The answer of {used.label} cannot be read") from error
        return Page(total=page.total, items=[_shown(found) for found in page.items])

    @post("/libraries/{library}/items", Permission.EDIT)
    def import_items(self, library: str, wanted: Import, user: CurrentUser) -> Imported:
        """Add items to a library."""
        content = self.context.service(LibraryStore).open(library, user)
        changes = []
        problems = []
        for item in wanted.items:
            change = adapt(item, content.schema)
            if change is None:
                problems.append(f"{title_of(item)}: this library has no items of the type '{item.type}'")
                continue
            change.folders = [wanted.folder] if wanted.folder else []
            changes.append(change)
        results = content.save(changes)
        for change, result in zip(changes, results, strict=True):
            if result.status is not Status.SAVED:
                problems.append(f"{title_of(change)}: {result.message}")
        return Imported(keys=[result.key for result in results if result.status is Status.SAVED], problems=problems)


def _shown(found: FoundItem) -> Found:
    item = found.item
    if found.record:
        # The new item keeps where its data comes from
        link = Statement(predicate=SAME_RECORD, kind=ObjectKind.IRI, object=found.record)
        item = item.model_copy(update={"statements": [link]})
    names = [creator.family for creator in item.creators or []]
    digits = "".join(character if character.isdecimal() else " " for character in item.fields.get("date", ""))
    return Found(
        **{**dict(found), "item": item},
        title=title_of(item),
        creators=", ".join(names[:3]) + (" et al." if len(names) > 3 else ""),
        year=next((number for number in digits.split() if len(number) == 4), ""),
        publication=item.fields.get("publicationTitle", ""),
    )
