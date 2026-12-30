"""A system like Zotero that exists only in memory: with versions, conflicts, delays, limits and a schema of its own.

The routes let tests act like somebody who uses the other system directly.
"""

import tempfile
import threading
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path

from bibliograph.plugin_api import (
    BibliographError,
    Conflict,
    EntityKind,
    FieldInfo,
    ItemContent,
    ItemFile,
    Labels,
    Library,
    LibraryProvider,
    NotFound,
    Permission,
    RemoteChanges,
    RemoteFolder,
    RemoteItem,
    RemoteLibrary,
    RemoteResult,
    Schema,
    Status,
    TypeInfo,
    User,
    file_version,
    get,
    new_key,
    post,
    provides,
    put,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel

_TYPES = {"book": "Book", "journalArticle": "Article", "note": "Note", "attachment": "Attachment"}
_FIELDS = {
    "title": "Title",
    "date": "Date",
    "publicationTitle": "Journal",
    "publisher": "Publisher",
    "remoteField": "Only here",
    "note": "Text",
    "url": "Address",
    "filename": "File name",
}

SCHEMA = Schema(
    types={
        "book": TypeInfo(fields=["title", "date", "publisher", "remoteField"], creators=["author", "editor"]),
        "journalArticle": TypeInfo(fields=["title", "publicationTitle", "date"], creators=["author"]),
        "note": TypeInfo(fields=["note"], creators=[]),
        "attachment": TypeInfo(fields=["title", "url", "filename"], creators=[]),
    },
    fields={
        "title": FieldInfo(),
        "date": FieldInfo(kind="date"),
        "publicationTitle": FieldInfo(names=EntityKind.JOURNAL),
        "publisher": FieldInfo(names=EntityKind.PUBLISHER),
        "remoteField": FieldInfo(),
        "note": FieldInfo(kind="long"),
        "url": FieldInfo(),
        "filename": FieldInfo(),
    },
    labels={"en": Labels(types=_TYPES, fields=_FIELDS, creators={"author": "Author", "editor": "Editor"})},
)


class Behaviour(BaseModel):
    """How the system behaves."""

    delay: float = 0
    """Seconds that each call takes"""
    offline: bool = False
    read_only: bool = False


class Offline(BibliographError):
    """The system cannot be reached."""

    status_code = 502
    code = "remote_unavailable"


class RemoteState:
    """One library in the other system."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.behaviour = Behaviour()
        self.version = 0
        self.items: dict[str, RemoteItem] = {}
        self.folders: dict[str, RemoteFolder] = {}
        self.deleted: dict[tuple[str, str], int] = {}
        self.files: dict[str, tuple[bytes, str, str]] = {}
        """Content, name and media type, by the keys of the attachments"""


class Connection(RemoteLibrary):
    """Access to a library for one user."""

    batch_size = 3

    def __init__(self, state: RemoteState):
        self._state = state

    def _call(self) -> None:
        time.sleep(self._state.behaviour.delay)
        if self._state.behaviour.offline:
            raise Offline("The other system cannot be reached")

    def can_edit(self) -> bool:
        """Whether tests have not made the library read-only."""
        return not self._state.behaviour.read_only

    def changes(self, since: int) -> RemoteChanges:
        """Everything that is newer."""
        self._call()
        state = self._state
        with state.lock:
            deleted = [entry for entry, version in state.deleted.items() if version > since]
            return RemoteChanges(
                version=state.version,
                items=[item for item in state.items.values() if item.version > since],
                folders=[folder for folder in state.folders.values() if folder.version > since],
                deleted_items=[key for kind, key in deleted if kind == "item"],
                deleted_folders=[key for kind, key in deleted if kind == "folder"],
            )

    def write_items(self, items: Sequence[RemoteItem]) -> list[RemoteResult]:
        """Create or replace items."""
        for item in items:
            assert not item.content.pids, "Identifiers must not leave Bibliograph"
            assert not item.content.statements, "Statements must not leave Bibliograph"
        return self._write(self._state.items, items)

    def write_folders(self, folders: Sequence[RemoteFolder]) -> list[RemoteResult]:
        """Create or replace folders."""
        return self._write(self._state.folders, folders)

    def delete_items(self, versions: Mapping[str, int]) -> list[RemoteResult]:
        """Delete items with their children."""
        return self._delete("item", self._state.items, versions)

    def delete_folders(self, versions: Mapping[str, int]) -> list[RemoteResult]:
        """Delete folders and those in them."""
        return self._delete("folder", self._state.folders, versions)

    def can_add_files(self) -> bool:
        """Files are stored too."""
        return self.can_edit()

    @contextmanager
    def open_file(self, key: str) -> Iterator[ItemFile]:
        """The file of an attachment."""
        self._call()
        if key not in self._state.files:
            raise NotFound("There is no such file")
        content, name, media_type = self._state.files[key]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "file"
            path.write_bytes(content)
            yield ItemFile(path, name, media_type)

    def add_file(self, source: Path, name: str, media_type: str, parent: str | None, key: str = "") -> str:
        """Store a file, and create the attachment."""
        key = key or new_key()
        self._state.files[key] = (source.read_bytes(), name, media_type)
        content = ItemContent(type="attachment", parent=parent, fields={"title": name, "filename": name})
        self.write_items([RemoteItem(key=key, version=0, content=content)])
        return key

    def replace_file(self, key: str, source: Path, seen: str) -> None:
        """Change a file, which gives the attachment a new version."""
        with self.open_file(key) as present:
            if file_version(present.path) != seen:
                raise Conflict("Somebody else has changed the file")
        _, name, media_type = self._state.files[key]
        self._state.files[key] = (source.read_bytes(), name, media_type)
        self.write_items([self._state.items[key]])

    def _write[T: (RemoteItem, RemoteFolder)](self, objects: dict[str, T], changes: Sequence[T]) -> list[RemoteResult]:
        assert len(changes) <= self.batch_size
        self._call()
        results = []
        with self._state.lock:
            self._state.version += 1
            version = self._state.version
            for change in changes:
                old = objects.get(change.key)
                if (old.version if old else 0) != change.version:
                    results.append(RemoteResult(status=Status.CONFLICT if old else Status.MISSING))
                elif isinstance(change, RemoteItem) and change.content.fields.get("title") == "refuse this":
                    results.append(RemoteResult(status=Status.REFUSED, message="Not this title"))
                else:
                    objects[change.key] = change.model_copy(update={"version": version})
                    results.append(RemoteResult(status=Status.SAVED, version=version))
        return results

    def _delete[T: (RemoteItem, RemoteFolder)](
        self, kind: str, objects: dict[str, T], versions: Mapping[str, int]
    ) -> list[RemoteResult]:
        assert len(versions) <= self.batch_size
        self._call()
        results = []
        with self._state.lock:
            self._state.version += 1
            for key, version in versions.items():
                if key in objects and objects[key].version != version:
                    results.append(RemoteResult(status=Status.CONFLICT))
                    continue
                gone = [key] if key in objects else []
                for above in gone:  # Grows while it is read
                    gone += [child.key for child in objects.values() if _parent(child) == above]
                for each in gone:
                    del objects[each]
                    self._state.deleted[kind, each] = self._state.version
                results.append(RemoteResult(status=Status.SAVED, version=self._state.version))
        return results


def _parent(child: RemoteItem | RemoteFolder) -> str | None:
    return child.content.parent if isinstance(child, RemoteItem) else child.parent


class Provider(LibraryProvider):
    """Libraries of the kind `remote`."""

    kind = "remote"
    label = "Simulated system"

    def __init__(self) -> None:
        self._states: dict[str, RemoteState] = {}

    @property
    def schema(self) -> Schema:
        """A small schema that differs from the built-in one."""
        return SCHEMA

    def state(self, library_id: str) -> RemoteState:
        """What the other system knows."""
        return self._states.setdefault(library_id, RemoteState())

    def open(self, library: Library, user: User | None) -> RemoteLibrary:
        """Access for a user; everybody has the same rights."""
        return Connection(self.state(library.id))


class Plugin(BasePlugin):
    """The provider, and routes for tests."""

    @provides(LibraryProvider)
    def provider(self) -> LibraryProvider:
        """There is one for all libraries."""
        self._provider = Provider()
        return self._provider

    @put("/libraries/{library}/behaviour", Permission.EDIT, status_code=204)
    def set_behaviour(self, library: str, behaviour: Behaviour) -> None:
        """Make the system slow, unreachable or read-only."""
        self._provider.state(library).behaviour = behaviour

    @get("/libraries/{library}/items", Permission.VIEW)
    def list_items(self, library: str) -> list[RemoteItem]:
        """What the other system has stored."""
        return list(self._provider.state(library).items.values())

    @post("/libraries/{library}/items/{key}", Permission.EDIT, status_code=204)
    def change_elsewhere(self, library: str, key: str, content: ItemContent) -> None:
        """Create or replace an item in the other system, without Bibliograph."""
        state = self._provider.state(library)
        with state.lock:
            state.version += 1
            state.items[key] = RemoteItem(key=key, version=state.version, content=content)

    @post("/libraries/{library}/deleted-items/{key}", Permission.EDIT, status_code=204)
    def delete_elsewhere(self, library: str, key: str) -> None:
        """Delete an item in the other system, without Bibliograph."""
        state = self._provider.state(library)
        with state.lock:
            state.version += 1
            del state.items[key]
            state.deleted["item", key] = state.version
