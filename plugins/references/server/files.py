"""The files of attachments in Bibliograph's own libraries, in the formats of Zotero."""

import shutil
import sqlite3
import tempfile
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from bibliograph.plugin_api import (
    LOCAL,
    InvalidRequest,
    LibrarySettings,
    LibrarySnapshots,
    LibraryValues,
    PluginContext,
    StorageSettings,
    new_key,
    storage_errors,
    storage_fields,
)
from pydantic import JsonValue
from zotero_storage import FileInfo, Storage

from .copy import FileRecord

TOKEN = "token"
"""Setting with the name of the directory of a library"""


class LibraryFiles:
    """The files of one library. What is known about them is in the file of the library, see `Copy.file`."""

    def __init__(self, storage: Storage):
        self._storage = storage
        self._new: set[str] = set()
        """Attachments that are about to be created"""
        self._lock = threading.Lock()

    @contextmanager
    def read(self, key: str, name: str) -> Iterator[Path]:
        """A copy of a file, which exists only as long as the context.

        Raises:
            NotFound: If the storage does not have it
        """
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "file"
            with storage_errors():
                self._storage.fetch(key, name, target)
            yield target

    def put(self, key: str, source: Path, file: FileRecord) -> None:
        """Store a file, in the place of an older one."""
        with storage_errors():
            self._storage.put(key, source, FileInfo(file.name, file.md5, file.mtime))

    @contextmanager
    def adding(self, key: str, source: Path, file: FileRecord) -> Iterator[None]:
        """Store the file of an attachment that is created in the context. If this fails, the file is deleted again."""
        with self._lock:
            self._new.add(key)
        try:
            self.put(key, source, file)
            try:
                yield
            except BaseException:
                with storage_errors():
                    self._storage.delete(key)
                raise
        finally:
            with self._lock:
                self._new.discard(key)

    @contextmanager
    def filling(self) -> Iterator[Callable[[str, Path, FileRecord], None]]:
        """Returns a function that stores the files of attachments that are created in the context. If this fails, they are deleted."""
        added: list[str] = []

        def add(key: str, source: Path, file: FileRecord) -> None:
            with self._lock:
                self._new.add(key)
            added.append(key)
            self.put(key, source, file)

        try:
            try:
                yield add
            except BaseException:
                for key in added:
                    with storage_errors():
                        self._storage.delete(key)
                raise
        finally:
            with self._lock:
                self._new.difference_update(added)

    def clean_up(self, library: sqlite3.Connection, snapshots: Iterator[sqlite3.Connection]) -> int:
        """Delete the files that neither the library nor a snapshot knows, and return their number.

        Args:
            library: Opens its first transaction only when it is used
            snapshots: All of them
        """
        with storage_errors():
            unknown = self._storage.keys()
        # The order matters: an attachment that is created now is either still in `_new`, or already in the library, and one
        # that is deleted now is either still in the library, or a snapshot from before knows it
        with self._lock:
            unknown -= self._new
        unknown -= _known(library)
        for snapshot in snapshots:
            if not unknown:
                break
            unknown -= _known(snapshot)
        for key in unknown:
            with storage_errors():
                self._storage.delete(key)
        return len(unknown)


def _known(connection: sqlite3.Connection) -> set[str]:
    """The attachments with a file."""
    if not connection.execute("SELECT 1 FROM sqlite_schema WHERE name = 'references_files'").fetchone():
        return set()  # The snapshot is older than files in our own libraries
    return {row[0] for row in connection.execute("SELECT item FROM references_files")}


class FileStores:
    """Finds the storage of each library, and has the settings for it."""

    def __init__(self, context: PluginContext):
        self._context = context
        self._opened: dict[str, LibraryFiles] = {}
        self._lock = threading.Lock()
        self.settings = LibrarySettings(
            context.plugin_id,
            context.library_settings,
            storage_fields(),
            kinds=[LOCAL],
            validate=self._validate,
            changed=self._forget,
            check=self._check,
        )

    def of(self, library_id: str) -> LibraryFiles:
        """The files of a library of our own."""
        with self._lock:
            files = self._opened.get(library_id)
            if files is None:
                settings = StorageSettings.read(self.settings.of(library_id))
                files = self._opened[library_id] = LibraryFiles(self._open(library_id, settings))
            return files

    def clean_up(self, library_id: str) -> None:
        """Delete files that nobody needs any more. Without somebody who knows the snapshots, all stay."""
        snapshots = self._context.services(LibrarySnapshots)
        if not snapshots or self._context.libraries.get(library_id).kind != LOCAL:
            return
        with self._context.libraries.open(library_id).read() as connection:
            number = self.of(library_id).clean_up(
                connection, (snapshot for each in snapshots for snapshot in each.read_all(library_id))
            )
        if number:
            self._context.logger.info("%d files of the library '%s' were deleted", number, library_id)

    def library_deleted(self, library_id: str) -> None:
        """Delete the files of deleted libraries in the data directory. Those in other places stay."""
        self._forget(library_id)
        used = {self._token(library.id, create=False) for library in self._context.libraries.list()}
        for path in self._directory.glob("*"):
            if path.name not in used:
                shutil.rmtree(path, ignore_errors=True)

    @property
    def _directory(self) -> Path:
        return self._context.directory / "files"

    def _forget(self, library_id: str) -> None:
        with self._lock:
            self._opened.pop(library_id, None)

    def _open(self, library_id: str, settings: StorageSettings) -> Storage:
        token = self._token(library_id)
        return settings.open(token, self._directory / token)

    def _token(self, library_id: str, *, create: bool = True) -> str:
        """Name of the directory of a library. Another library with the same ID, after this one was deleted, gets another."""
        store = self._context.library_settings
        token = store.get(library_id, TOKEN)
        if isinstance(token, str) or not create:
            return str(token or "")
        new = f"{library_id}-{new_key()}"
        store.set(library_id, {TOKEN: new})
        return new

    def _validate(self, present: LibraryValues, changes: Mapping[str, JsonValue]) -> None:
        """Refuse another storage as long as it does not have the files of the library."""
        settings = StorageSettings.read(present, changes)
        settings.check()
        if settings.place == StorageSettings.read(present).place:
            return
        with self._context.libraries.open(present.library_id).read() as connection:
            needed = _known(connection)
        if not needed:
            return
        with storage_errors():
            missing = needed - self._open(present.library_id, settings).keys()
        if missing:
            raise InvalidRequest(
                f"This library has files already, and {len(missing)} of them are not in the new storage. You can choose another place of the same kind after you have copied the directory of the library there. Its name ends with '{self._token(present.library_id)}'"
            )

    def _check(self, library_id: str) -> str:
        with storage_errors():
            self._open(library_id, StorageSettings.read(self.settings.of(library_id))).check()
        return "The storage for files works."
