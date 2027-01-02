"""Items of libraries: storage for all kinds of libraries, and the routes for the table and the editor."""

import sqlite3
import tempfile
import threading
from collections import defaultdict
from collections.abc import AsyncIterator, Callable, Collection, Iterable, Iterator, Sequence
from contextlib import ExitStack, asynccontextmanager
from functools import partial
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from bibliograph.plugin_api import (
    LOCAL,
    AddressPart,
    AddressParts,
    Authorities,
    Contribution,
    ContributionsDeleted,
    CurrentUser,
    Entity,
    EntityKind,
    File,
    Folder,
    InvalidRequest,
    Item,
    ItemChange,
    ItemFile,
    ItemPage,
    ItemQuery,
    ItemSet,
    Library,
    LibraryChanged,
    LibraryContent,
    LibraryDeleted,
    LibraryProvider,
    LibraryRestored,
    LibrarySettings,
    LibraryStore,
    LibraryUnavailable,
    NamesChanged,
    NotFound,
    OriginalItem,
    Permission,
    PluginContext,
    PluginSettings,
    PublicationIndexes,
    QueryLanguage,
    RemoteLibrary,
    RestoreStep,
    Schema,
    Search,
    SnapshotsChanged,
    User,
    WriteResult,
    delete,
    file_version,
    get,
    migration,
    on,
    post,
    provides,
    put,
    recorded_people,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from fastapi import Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .content import Content
from .copy import Copy
from .files import FileStores
from .indexes import Indexes
from .people import PEOPLE, PEOPLE_FIELD, Contributor, People, contributors
from .public import PublicContent
from .tables import add_files, add_links, add_named_people, add_names, add_people, add_search, add_statements, create

MAX_CHANGES = 1000
"""Per request. More are the work of a job"""


MAX_FILE_SIZE = 500_000_000
SHOWN_TYPES = frozenset({"application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp"})
"""Media types that browsers show without running scripts in them. All other files are saved"""


class NewFile(BaseModel):
    """A file that was added."""

    key: str
    """Key of the attachment"""


class FileVersion(BaseModel):
    """A file that was changed."""

    version: str
    """The new version, which `ETag` contains too when the file is opened"""


class LibraryDescription(BaseModel):
    """What the client needs to know to show and edit a library."""

    schema_: Schema = Field(alias="schema")
    can_edit: bool
    """Whether the system that the content belongs to allows changes. The user's right is checked in addition"""
    can_add_files: bool


class LibraryInfo(BaseModel):
    """What users want to know about a library."""

    system: str
    """Name of the other system that the content belongs to. Empty for our own libraries"""
    web_page: str
    """Address of a page about the library in that system, or empty"""
    items: int
    can_edit: bool
    """See `LibraryDescription`"""
    can_add_files: bool
    has_identifiers: bool
    """Whether names can be linked with authority files"""


def built_in_schema() -> Schema:
    """Types and fields of our own libraries."""
    return Schema.model_validate_json((Path(__file__).parent / "schema.json").read_text(encoding="utf-8"))


class Store(LibraryStore):
    """Opens libraries."""

    def __init__(self, context: PluginContext):
        self._context = context
        self._schema = built_in_schema()
        self.files = FileStores(context)
        self.settings = PluginSettings(
            context.plugin_id, context.settings, [PEOPLE_FIELD], changed=self.delete_contributions_if_wanted
        )
        self._locks: defaultdict[str, threading.RLock] = defaultdict(threading.RLock)

    @property
    def schema(self) -> Schema:
        """Types and fields of our own libraries."""
        return self._schema

    def provider(self, library: Library) -> LibraryProvider:
        """What connects a library with the system that its content belongs to."""
        for provider in self._context.services(LibraryProvider):
            if provider.kind == library.kind:
                return provider
        raise LibraryUnavailable(f"The plugin for libraries of the kind '{library.kind}' does not run")

    def open(self, library_id: str, user: User | None) -> LibraryContent:
        """The content of a library, whichever system it belongs to. Who is no member sees only what is public."""
        released = self._context.access.released(user, library_id) if user else None
        if released is None:
            return self._open(library_id, user, self._parse)
        # Not on behalf of the user, so that nothing is fetched from another system for a visitor
        return PublicContent(
            partial(self._open, library_id, None), self._parse, released, self._context.private_predicates()
        )

    def _open(
        self, library_id: str, user: User | None, parse: Callable[[str, Schema], Search | None]
    ) -> LibraryContent:
        library = self._context.libraries.get(library_id)
        schema: Schema = self._schema
        remote: RemoteLibrary | None = None
        if library.kind != LOCAL:
            provider = self.provider(library)
            schema, opened = provider.schema, provider.open(library, user)
            if isinstance(opened, LibraryContent):
                return opened
            remote = opened
        database = self._context.libraries.open(library_id)
        return Content(
            library_id,
            database,
            schema,
            remote,
            parse,
            self._locks[library_id],
            self._context.emit,
            self._authorities(),
            partial(self.files.of, library_id),
            partial(self._among, library_id, user),
            self._context.private_predicates,
            self._person(user),
            self._records(),
        )

    def _person(self, user: User | None) -> str:
        """Who is noted for changes of this user."""
        return user.id if user and self._records() else ""

    def _records(self) -> bool:
        return self.settings.text(PEOPLE) == People.RECORD

    def delete_contributions_if_wanted(self, only: str | None = None) -> None:
        """Delete who has created and changed items, if an administrator has chosen this.

        Args:
            only: ID of a library. None: all
        """
        if self.settings.text(PEOPLE) != People.DELETE:
            return
        for library in self._context.libraries.list():
            if only in (None, library.id):
                with self._locks[library.id], self._context.libraries.open(library.id).write() as connection:
                    Copy(connection, self._schema).forget_people()
        self._context.emit(ContributionsDeleted())

    def fill(
        self,
        library_id: str,
        folders: Sequence[Folder],
        items: Iterable[OriginalItem],
        entities: Iterable[Entity] = (),
        user: User | None = None,
    ) -> None:
        """Write the whole content of a new library."""
        content = self._open(library_id, user, self._parse)
        if self._context.libraries.get(library_id).kind != LOCAL or not isinstance(content, Content):
            raise InvalidRequest("The content of this library belongs to another system")
        content.fill(folders, items, entities)

    def renew_names(self, pids: Sequence[str], only: str | None = None) -> None:
        """Show names from authority files that have changed.

        Args:
            pids: Their identifiers. If it is empty, all for which there is no name yet
            only: ID of a library. None: all
        """
        for library in self._context.libraries.list():
            if only not in (None, library.id):
                continue
            database = self._context.libraries.open(library.id)
            # Only the file of the library is needed, whichever system it belongs to
            content = Content(
                library.id,
                database,
                self._schema,
                None,
                self._parse,
                self._locks[library.id],
                self._context.emit,
                self._authorities(),
                partial(self.files.of, library.id),
                partial(self._among, library.id, None),
                self._context.private_predicates,
            )
            content.renew_names(pids)

    def _authorities(self) -> Authorities | None:
        return next(iter(self._context.services(Authorities)), None)

    def _among(self, library: str, user: User | None, set_id: str, content: LibraryContent) -> Collection[str]:
        for each in self._context.services(ItemSet):
            if each.id == set_id:
                return each.keys(library, content, user)
        raise InvalidRequest(f"There are no items called '{set_id}'")

    def _parse(self, text: str, schema: Schema) -> Search | None:
        if not text.strip():
            return None
        languages = self._context.services(QueryLanguage)
        if not languages:
            raise InvalidRequest("No plugin for searching is switched on")
        return languages[0].parse(text, schema)


class Versions(RestoreStep):
    """Lets the versions of a library continue when older content comes back."""

    def adjust(self, current: sqlite3.Connection, restored: sqlite3.Connection) -> None:
        """Everything counts as changed."""
        schema = built_in_schema()
        Copy(restored, schema).count_from(Copy(current, schema))


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @migration(File.LIBRARY, 1)
    def create_tables(self, connection: sqlite3.Connection) -> None:
        """Items, folders and entities."""
        create(connection)

    @migration(File.LIBRARY, 2)
    def add_search(self, connection: sqlite3.Connection) -> None:
        """Trash and search index."""
        add_search(connection)

    @migration(File.LIBRARY, 3)
    def add_names(self, connection: sqlite3.Connection) -> None:
        """Names from authority files."""
        add_names(connection)

    @migration(File.LIBRARY, 4)
    def add_links(self, connection: sqlite3.Connection) -> None:
        """Several identifiers for a name."""
        add_links(connection)

    @migration(File.LIBRARY, 5)
    def add_statements(self, connection: sqlite3.Connection) -> None:
        """Statements of items."""
        add_statements(connection)
        # Items from before the second migration are not in the search index yet
        Copy(connection, built_in_schema()).index_missing()

    @migration(File.LIBRARY, 6)
    def add_files(self, connection: sqlite3.Connection) -> None:
        """Files of attachments."""
        add_files(connection)

    @migration(File.LIBRARY, 7)
    def add_people(self, connection: sqlite3.Connection) -> None:
        """Who has created and changed items."""
        add_people(connection)

    @migration(File.LIBRARY, 8)
    def add_named_people(self, connection: sqlite3.Connection) -> None:
        """People whom only another system knows."""
        add_named_people(connection)

    @on(NamesChanged)
    def renew_names(self, event: NamesChanged) -> None:
        """Show other names in all libraries."""
        self._store.renew_names(event.pids)

    @provides(AddressParts)
    def address_parts(self) -> AddressParts:
        """What the address of the page can tell."""
        return AddressParts(
            [
                AddressPart(
                    id="list",
                    labels={"en": "Trash, duplicates and other lists", "de": "Papierkorb, Dubletten und andere Listen"},
                    needs=["library"],
                ),
                AddressPart(id="item", labels={"en": "Selected item", "de": "Ausgewählter Eintrag"}, needs=["library"]),
                AddressPart(id="page", labels={"en": "Page of the editor", "de": "Seite des Editors"}, needs=["item"]),
            ]
        )

    @provides(RestoreStep)
    def versions(self) -> RestoreStep:
        """For plugins that restore libraries."""
        return Versions()

    @on(LibraryRestored)
    def show_restored(self, event: LibraryRestored) -> None:
        """Let the clients load everything again, and look for names that the older content does not have."""
        self._indexes.forget(event.library)  # Items can have disappeared without a trace
        with self.context.libraries.open(event.library).read() as connection:
            version = Copy(connection, built_in_schema()).version()
        self.context.emit(LibraryChanged(library=event.library, version=version, many=True, folders=True, names=True))
        self._store.renew_names([], event.library)
        self._store.delete_contributions_if_wanted(event.library)

    @provides(LibraryStore)
    def store(self) -> LibraryStore:
        """Other plugins use the same store."""
        self._store = Store(self.context)
        return self._store

    @provides(PublicationIndexes)
    def publication_indexes(self) -> PublicationIndexes:
        """For plugins that recognize publications."""
        self._indexes = Indexes()
        return self._indexes

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """Whether it is recorded who creates and changes items."""
        return self._store.settings

    @provides(LibrarySettings)
    def library_settings(self) -> LibrarySettings:
        """Where the files of our own libraries are."""
        return self._store.files.settings

    @on(SnapshotsChanged)
    def delete_unknown_files(self, event: SnapshotsChanged) -> None:
        """Delete the files of attachments that no snapshot knows any more."""
        self._store.files.clean_up(event.library)

    @on(LibraryDeleted)
    def delete_files(self, event: LibraryDeleted) -> None:
        """Delete the files of the library."""
        self._indexes.forget(event.library)
        self._store.files.library_deleted(event.library)

    @get("/libraries/{library}", Permission.VISIT)
    def describe_library(self, library: str, user: CurrentUser) -> LibraryDescription:
        """Types and fields of a library, and whether it can be changed."""
        content = self._store.open(library, user)
        return LibraryDescription(
            schema=content.schema, can_edit=content.can_edit(), can_add_files=content.can_add_files()
        )

    @get("/libraries/{library}/info", Permission.VIEW)
    def library_info(self, library: str, user: CurrentUser) -> LibraryInfo:
        """What users want to know about a library."""
        described = self.context.libraries.get(library)
        content = self._store.open(library, user)
        provider = None if described.kind == LOCAL else self._store.provider(described)
        return LibraryInfo(
            system=(provider.label or provider.kind) if provider else "",
            web_page=provider.web_page(described) if provider else "",
            items=content.find(ItemQuery(limit=1)).total,
            can_edit=content.can_edit(),
            can_add_files=content.can_add_files(),
            has_identifiers=content.schema.identifiers,
        )

    @post("/libraries/{library}/refresh", Permission.VIEW, status_code=204)
    def refresh_library(self, library: str, user: CurrentUser) -> None:
        """Fetch changes from the system that the content belongs to. An event tells about them."""
        self._store.open(library, user).refresh()

    @get("/libraries/{library}/items", Permission.VISIT)
    def find_items(self, library: str, query: Annotated[ItemQuery, Query()], user: CurrentUser) -> ItemPage:
        """Search and sort items."""
        return self._store.open(library, user).find(query)

    @get("/libraries/{library}/items/{key}", Permission.VISIT)
    def get_item(self, library: str, key: str, user: CurrentUser) -> Item:
        """One item with everything that belongs to it."""
        items = self._store.open(library, user).get([key])
        if not items:
            raise NotFound("This item does not exist any more")
        return items[0]

    @get("/libraries/{library}/items/{key}/children", Permission.VISIT)
    def list_children(self, library: str, key: str, user: CurrentUser) -> list[Item]:
        """The notes and attachments of an item, the oldest first."""
        return self._store.open(library, user).children([key])

    @get("/libraries/{library}/items/{key}/people", Permission.VIEW)
    def list_people(self, library: str, key: str, user: CurrentUser) -> list[Contributor]:
        """Who has created and changed an item, for members of the library. First the creator, then the latest changes."""
        if self._store.settings.text(PEOPLE) == People.DELETE:
            return []  # Another system can still know it
        found: list[Contribution] = self._store.open(library, user).contributions([key]).get(key, [])
        return contributors(found, self.context.describe_people(recorded_people(found)))

    @post("/libraries/{library}/items", Permission.EDIT)
    def save_items(self, library: str, changes: list[ItemChange], user: CurrentUser) -> list[WriteResult[Item]]:
        """Create and change items. There is a result for each, in the same order."""
        _check_number(changes)
        return self._store.open(library, user).save(changes)

    @post("/libraries/{library}/deleted-items", Permission.EDIT)
    def delete_items(self, library: str, versions: dict[str, int], user: CurrentUser) -> list[WriteResult[Item]]:
        """Delete items with their notes and attachments. The body has the versions by the keys."""
        _check_number(list(versions))
        return self._store.open(library, user).delete(versions)

    @get("/libraries/{library}/items/{key}/file", Permission.VISIT)
    def open_file(self, library: str, key: str, user: CurrentUser) -> StreamingResponse:
        """The file of an attachment."""
        stack = ExitStack()
        file = stack.enter_context(self._store.open(library, user).open_file(key))
        return StreamingResponse(_read(file, stack), media_type=file.media_type, headers=file_headers(file))

    @post("/libraries/{library}/items/{key}/files", Permission.EDIT)
    async def add_file(
        self, library: str, key: str, name: Annotated[str, Query(max_length=1000)], request: Request, user: CurrentUser
    ) -> NewFile:
        """Attach a file to an item. The body is the content of the file, and its media type is that of the request."""
        async with _received(request) as path:
            media_type = request.headers.get("Content-Type", "").partition(";")[0].strip()

            def add() -> str:
                return self._store.open(library, user).add_file(
                    path, name, media_type or "application/octet-stream", key
                )

            return NewFile(key=await run_in_threadpool(add))

    @put("/libraries/{library}/items/{key}/file", Permission.EDIT)
    async def replace_file(
        self, library: str, key: str, seen: Annotated[str, Query(max_length=100)], request: Request, user: CurrentUser
    ) -> FileVersion:
        """Change the content of a file. The body is the new content, and `seen` the `ETag` of the file that it is based on."""
        async with _received(request) as path:

            def change() -> str:
                self._store.open(library, user).replace_file(key, path, seen)
                return file_version(path)

            return FileVersion(version=await run_in_threadpool(change))

    @get("/libraries/{library}/entities", Permission.VIEW)
    def list_entities(self, library: str, user: CurrentUser, kind: EntityKind | None = None) -> list[Entity]:
        """The names that the library itself knows for identifiers."""
        return self._store.open(library, user).entities(kind)

    @put("/libraries/{library}/entities", Permission.EDIT, status_code=204)
    def save_entity(self, library: str, entity: Entity, user: CurrentUser) -> None:
        """Add or replace the name for an identifier."""
        self._store.open(library, user).save_entity(entity)

    @delete("/libraries/{library}/entities", Permission.EDIT, status_code=204)
    def delete_entity(self, library: str, pid: str, user: CurrentUser) -> None:
        """Forget the name for an identifier. Items keep the identifier."""
        self._store.open(library, user).delete_entity(pid)


def file_headers(file: ItemFile) -> dict[str, str]:
    """Headers for a file that somebody else may have written, so that it cannot run a script in the application."""
    place = "inline" if file.media_type in SHOWN_TYPES else "attachment"
    return {
        "Content-Disposition": f"{place}; filename*=UTF-8''{quote(file.name, safe='')}",
        "Content-Length": str(file.path.stat().st_size),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-cache",
        "ETag": f'"{file_version(file.path)}"',
    }


@asynccontextmanager
async def _received(request: Request) -> AsyncIterator[Path]:
    """The body of a request, as a file that exists only as long as the context."""
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "file"
        size = 0
        with path.open("wb") as file:
            async for part in request.stream():
                size += len(part)
                if size > MAX_FILE_SIZE:
                    raise InvalidRequest(f"A file can have at most {MAX_FILE_SIZE // 1_000_000} MB")
                file.write(part)
        yield path


def _read(file: ItemFile, stack: ExitStack) -> Iterator[bytes]:
    with stack, file.path.open("rb") as content:
        while part := content.read(1 << 18):
            yield part


def _check_number(changes: Sequence[object]) -> None:
    if len(changes) > MAX_CHANGES:
        raise InvalidRequest(f"A request can change at most {MAX_CHANGES} items")
