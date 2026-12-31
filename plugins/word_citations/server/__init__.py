"""An add-in for Word that inserts items of libraries in Zotero as citations, which Zotero's own add-in then takes over."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from typing import Annotated

from bibliograph.plugin_api import (
    BibliographError,
    CslItem,
    CurrentUser,
    ItemAddresses,
    LibraryAccess,
    LibraryChanged,
    LibraryDeleted,
    LibraryRestored,
    LibraryStore,
    NotFound,
    Permission,
    PluginContext,
    User,
    UserDeleted,
    get,
    on,
    on_start,
    post,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from fastapi import Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .index import SuggestionIndex

PANE = Path(__file__).parent / "pane"
FILES = {file.name: file for file in PANE.iterdir() if file.is_file()}
ZOTERO = "http://zotero.org/"
"""What the addresses of items begin with that Zotero's add-in finds"""
MAX_SUGGESTIONS = 10


class SuggestedItem(BaseModel):
    """An item that fits what was typed."""

    library: str
    """ID of the library"""
    library_name: str
    key: str
    uri: str
    """Address by which Zotero finds the item"""
    csl: CslItem
    """The item in CSL-JSON, for Zotero as long as it does not have the item"""


class Suggestions(BaseModel):
    """What was found."""

    items: list[SuggestedItem]
    """The best first"""
    unfinished: list[str]
    """Names of the libraries that are still being read for the first time"""


class Readiness(BaseModel):
    """Which libraries of the user the add-in can use."""

    libraries: list[str]
    """Names of those in Zotero with a copy in Bibliograph"""
    left_out: list[str]
    """Names of those in Zotero without a copy. Each search would have to wait for Zotero"""


class Use(BaseModel):
    """An item that was cited."""

    library: str = Field(max_length=200)
    key: str = Field(max_length=200)


class Plugin(BasePlugin):
    """The server side of the plugin."""

    def __init__(self, context: PluginContext):
        super().__init__(context)
        self._waiting: set[tuple[str, str]] = set()
        self._reading = ""
        self._lock = Lock()

    @on_start
    def open_index(self) -> None:
        """One thread keeps the index up to date, so that nobody who types has to wait for it."""
        self._index = SuggestionIndex(self.context.directory / "suggestions.db")
        self._worker = ThreadPoolExecutor(1, thread_name_prefix="word-citations")
        self.context.on_stop(self._index.close)
        self.context.on_stop(lambda: self._worker.shutdown(cancel_futures=True))

    # Changes

    @on(LibraryChanged)
    def read_changes(self, event: LibraryChanged) -> None:
        """The content of a library has changed."""
        self._update_later(event.library, None)

    @on(LibraryRestored)
    def read_again(self, event: LibraryRestored) -> None:
        """The whole content was replaced."""
        self._index.forget(event.library)
        self._update_later(event.library, None)

    @on(LibraryDeleted)
    def forget_library(self, event: LibraryDeleted) -> None:
        """A library was deleted."""
        self._index.forget(event.library)

    @on(UserDeleted)
    def forget_user(self, event: UserDeleted) -> None:
        """Delete what the user has cited."""
        self._index.forget_user(event.user)

    # Routes for the add-in

    @post("/preparation")
    def prepare(self, user: CurrentUser) -> Readiness:
        """Called when the add-in starts: looks for changes, also in Zotero, and tells which libraries can be used."""
        ready, left_out = [], []
        for library, _ in self._zotero_libraries(user):
            if self._has_copy(library.id):
                ready.append(library.name)
                self._update_later(library.id, user)
            else:
                left_out.append(library.name)
        return Readiness(libraries=ready, left_out=left_out)

    @get("/suggestions")
    def suggest(self, text: Annotated[str, Query(max_length=300)], user: CurrentUser) -> Suggestions:
        """Items of all libraries in Zotero that the user can see."""
        libraries = {library.id: (library, prefix) for library, prefix in self._zotero_libraries(user)}
        found = self._index.find(text, list(libraries), user.id, MAX_SUGGESTIONS)
        with self._lock:
            unfinished = {library for library, _ in self._waiting} | {self._reading}
        unfinished -= self._index.known()
        return Suggestions(
            items=[
                SuggestedItem(
                    library=each.library,
                    library_name=libraries[each.library][0].name,
                    key=each.key,
                    uri=f"{libraries[each.library][1]}{each.key}",
                    csl=each.csl,
                )
                for each in found
            ],
            unfinished=[library.name for library, _ in libraries.values() if library.id in unfinished],
        )

    @post("/uses", status_code=204)
    def note_use(self, use: Use, user: CurrentUser) -> None:
        """Remember what was cited."""
        if use.library not in {library.id for library, _ in self._zotero_libraries(user)}:
            raise NotFound("There is no such library")
        self._index.note_use(user.id, use.library, use.key)

    # The add-in stores these addresses, so they stay the same if the version of the API changes
    @get("/word/{name}", Permission.PUBLIC, at_root=True, response_class=FileResponse)
    def file(self, name: str) -> FileResponse:
        """A file of the add-in, or of the page with the instructions."""
        if name not in FILES:
            raise NotFound("There is no such file")
        # Word would go on using old files for some time
        return FileResponse(FILES[name], headers={"Cache-Control": "no-cache"})

    # Reading

    def _zotero_libraries(self, user: User) -> Iterator[tuple[LibraryAccess, str]]:
        """The libraries of the user that are in Zotero, with the beginning of the addresses of their items."""
        for library in self.context.access.libraries(user):
            if prefix := self._prefix(library.id):
                yield library, prefix

    def _prefix(self, library: str) -> str | None:
        found = (each.prefix(library) for each in self.context.services(ItemAddresses))
        return next((prefix for prefix in found if prefix and prefix.startswith(ZOTERO)), None)

    def _has_copy(self, library: str) -> bool:
        try:
            return self.context.service(LibraryStore).open(library, None).can_read_all()
        except BibliographError:
            return False

    def _update_later(self, library: str, user: User | None) -> None:
        """Read the changes of a library in the background.

        Args:
            library: ID of the library
            user: Somebody who may see it. Then its synchronization with Zotero begins too, if the last one is old
        """
        task = (library, user.id if user else "")
        with self._lock:
            if task in self._waiting:
                return
            self._waiting.add(task)
        try:
            self._worker.submit(self._update, library, user, task)
        except RuntimeError:  # The plugin is stopping
            self._waiting.discard(task)

    def _update(self, library: str, user: User | None, task: tuple[str, str]) -> None:
        with self._lock:
            self._reading = library
            self._waiting.discard(task)  # What changes from now on needs another run
        try:
            content = self.context.service(LibraryStore).open(library, user) if self._prefix(library) else None
            if content and content.can_read_all():
                self._index.update(library, content)
            elif library in self._index.known():
                self._index.forget(library)
        except BibliographError as error:
            self.context.logger.warning("Cannot read the library '%s' for suggestions: %s", library, error)
        except Exception:
            self.context.logger.exception("Cannot read the library '%s' for suggestions", library)
        finally:
            with self._lock:
                self._reading = ""
