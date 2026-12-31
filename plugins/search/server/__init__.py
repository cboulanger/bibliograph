"""Search in the open library and in all libraries, and searches that are saved in a library."""

import heapq
import sqlite3
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from typing import Annotated

from bibliograph.plugin_api import (
    AddressPart,
    AddressParts,
    ArchivePart,
    BibliographError,
    CurrentUser,
    File,
    InvalidRequest,
    ItemPage,
    ItemQuery,
    ItemRow,
    LibraryAccess,
    LibraryEvent,
    LibraryRestored,
    LibraryStore,
    NotFound,
    Permission,
    PluginContext,
    QueryLanguage,
    SortKey,
    delete,
    get,
    migration,
    new_key,
    on,
    post,
    provides,
    sort_text,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from fastapi import Query
from pydantic import BaseModel, Field, JsonValue, TypeAdapter, ValidationError

from .language import Language

MAX_RESULTS = 1000
DEFAULT_RESULTS = 200
MIN_PAGE_SIZE = 10
THREADS = 8


class FoundItem(ItemRow):
    """An item in one of the libraries."""

    library: str
    """ID of the library"""


class LibraryResult(BaseModel):
    """What was found in one library."""

    id: str
    name: str
    total: int = 0
    problem: str = ""
    """Why the library could not be searched"""


class Results(BaseModel):
    """What was found in all libraries."""

    libraries: list[LibraryResult]
    items: list[FoundItem]
    """Sorted, and at most as many as asked for"""


class SavedSearch(BaseModel):
    """A search that has a name."""

    id: str
    name: str
    text: str


class NewSearch(BaseModel):
    """A search to save."""

    name: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=1000)


class SavedSearchesChanged(LibraryEvent, name="search.saved_changed"):
    """A search was saved or deleted."""


class SavedSearches(ArchivePart):
    """The saved searches in archives of libraries."""

    def __init__(self, context: PluginContext):
        self._context = context

    def write(self, library: str) -> JsonValue:
        """Name and text of each search."""
        return [{"name": saved.name, "text": saved.text} for saved in read_searches(self._context, library)] or None

    def read(self, library: str, data: JsonValue) -> None:
        """Save the searches."""
        try:
            searches = TypeAdapter(list[NewSearch]).validate_python(data)
        except ValidationError as error:
            raise InvalidRequest("The saved searches in the archive have a wrong form") from error
        with self._context.libraries.open(library).write() as connection:
            connection.executemany(
                "INSERT INTO search_saved VALUES (?, ?, ?)", [(new_key(), each.name, each.text) for each in searches]
            )


def read_searches(context: PluginContext, library: str) -> list[SavedSearch]:
    """The saved searches of a library, sorted by name."""
    with context.libraries.open(library).read() as connection:
        rows = connection.execute("SELECT id, name, text FROM search_saved").fetchall()
    return sorted((SavedSearch(**row) for row in rows), key=lambda saved: sort_text(saved.name))


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @provides(AddressParts)
    def address_parts(self) -> AddressParts:
        """What the address of the page can tell."""
        return AddressParts([AddressPart(id="search", labels={"en": "Search", "de": "Suche"}, needs=["library"])])

    @provides(QueryLanguage)
    def language(self) -> QueryLanguage:
        """The store of the libraries uses it for the parameter `search` of queries."""
        return Language()

    @migration(File.LIBRARY, 1)
    def create_tables(self, connection: sqlite3.Connection) -> None:
        """Saved searches."""
        connection.execute("CREATE TABLE search_saved (id TEXT PRIMARY KEY, name TEXT NOT NULL, text TEXT NOT NULL)")

    @provides(ArchivePart)
    def archive_part(self) -> ArchivePart:
        """The saved searches."""
        return SavedSearches(self.context)

    @on(LibraryRestored)
    def show_restored(self, event: LibraryRestored) -> None:
        """The saved searches were replaced too."""
        self.context.emit(SavedSearchesChanged(library=event.library))

    @get("/items", Permission.VISIT)
    def search_all(
        self,
        search: str,
        user: CurrentUser,
        sort: SortKey = SortKey.CREATORS,
        descending: bool = False,
        limit: int = DEFAULT_RESULTS,
    ) -> Results:
        """Search in all libraries that the user can reach."""
        if not search.strip():
            raise InvalidRequest("Please enter what to search for")
        try:
            query = ItemQuery(search=search, sort=sort, descending=descending, limit=min(max(limit, 1), MAX_RESULTS))
        except ValueError as error:
            raise InvalidRequest("This search is too long") from error
        store = self.context.service(LibraryStore)
        libraries = self.context.access.libraries(user)
        # Most of the rows that a library finds are not needed, and reading them takes much longer than searching
        page_size = max(MIN_PAGE_SIZE, 2 * query.limit // max(1, len(libraries)))

        def find(library: LibraryAccess, offset: int = 0) -> ItemPage | BibliographError:
            page = query.model_copy(update={"offset": offset, "limit": min(page_size, query.limit)})
            try:
                return store.open(library.id, user).find(page)
            except BibliographError as error:
                return error

        def rows(library: LibraryAccess, page: ItemPage | BibliographError) -> Iterator[FoundItem]:
            offset = 0
            while isinstance(page, ItemPage) and page.items:
                yield from (FoundItem(**row.model_dump(), library=library.id) for row in page.items)
                offset += len(page.items)
                if offset >= page.total:
                    return
                page = find(library, offset)

        with ThreadPoolExecutor(THREADS) as pool:
            pages = list(pool.map(find, libraries))
        errors = [page for page in pages if isinstance(page, BibliographError)]
        if errors and len(errors) == len(pages):
            raise errors[0]  # Probably a mistake in the search
        results = [
            LibraryResult(id=library.id, name=library.name, problem=page.message)
            if isinstance(page, BibliographError)
            else LibraryResult(id=library.id, name=library.name, total=page.total)
            for library, page in zip(libraries, pages, strict=True)
        ]
        found = [rows(library, page) for library, page in zip(libraries, pages, strict=True)]
        merged = heapq.merge(*found, key=lambda item: sort_text(str(getattr(item, sort.value))), reverse=descending)
        return Results(libraries=results, items=list(islice(merged, query.limit)))

    @get("/libraries/{library}/check-search", Permission.VISIT, status_code=204)
    def check_search(self, library: str, search: Annotated[str, Query(max_length=1000)], user: CurrentUser) -> None:
        """Report mistakes in a search before it is used."""
        Language().parse(search, self.context.service(LibraryStore).open(library, user).schema)

    @get("/libraries/{library}/searches", Permission.VIEW)
    def list_searches(self, library: str) -> list[SavedSearch]:
        """The saved searches of a library, sorted by name."""
        return read_searches(self.context, library)

    @post("/libraries/{library}/searches", Permission.EDIT)
    def save_search(self, library: str, search: NewSearch) -> SavedSearch:
        """Save a search for all users of the library. It replaces one with the same name."""
        name = search.name.strip()
        if not name:
            raise InvalidRequest("The name is empty")
        saved = SavedSearch(id=new_key(), name=name, text=search.text)
        with self.context.libraries.open(library).write() as connection:
            connection.execute("DELETE FROM search_saved WHERE name = ?", (saved.name,))
            connection.execute("INSERT INTO search_saved VALUES (?, ?, ?)", (saved.id, saved.name, saved.text))
        self.context.emit(SavedSearchesChanged(library=library))
        return saved

    @delete("/libraries/{library}/searches/{search}", Permission.EDIT, status_code=204)
    def delete_search(self, library: str, search: str) -> None:
        """Delete a saved search."""
        with self.context.libraries.open(library).write() as connection:
            if not connection.execute("DELETE FROM search_saved WHERE id = ?", (search,)).rowcount:
                raise NotFound("This search does not exist any more")
        self.context.emit(SavedSearchesChanged(library=library))
