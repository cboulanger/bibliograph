"""The list of libraries and their files. The core knows nothing about the content of a library."""

import logging
import re
import sqlite3
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from bibliograph.database import IDLE_TIMEOUT, Database, DatabaseError, Migration
from bibliograph.errors import Conflict, InvalidRequest, LibraryUnavailable, NotFound

logger = logging.getLogger(__name__)

# IDs are file names
VALID_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


@dataclass(frozen=True)
class Library:
    """One bibliographic database."""

    id: str
    name: str


class Libraries:
    """Creates, opens and deletes libraries. Whether a user may do that is checked by the caller, see `Access`."""

    def __init__(self, database: Database, directory: Path, migrations: Callable[[], Sequence[Migration]]):
        """
        Args:
            database: `app.db`, which contains the list
            directory: Where the files are
            migrations: Returns the migrations that the active plugins have for library files
        """
        self._database = database
        self._directory = directory
        self._migrations = migrations
        self._open: dict[str, Database] = {}
        self._lock = threading.Lock()

    def list(self) -> list[Library]:
        """All libraries, sorted by name."""
        with self._database.read() as connection:
            rows = connection.execute("SELECT id, name FROM libraries ORDER BY name COLLATE NOCASE").fetchall()
        return [Library(row["id"], row["name"]) for row in rows]

    def add(self, library_id: str, name: str) -> Library:
        """Create an empty library.

        Args:
            library_id: Permanent ID and name of the file: lower-case letters, digits, `-` and `_`
            name: Name for the users
        """
        if not VALID_ID.fullmatch(library_id):
            raise InvalidRequest("The ID may contain only lower-case letters, digits, '-' and '_'")
        library = Library(library_id, name.strip() or library_id)
        if self._path(library_id).exists():
            raise Conflict(f"There is already a file for a library '{library_id}'")
        with self._database.write() as connection:
            try:
                connection.execute("INSERT INTO libraries VALUES (?, ?)", (library.id, library.name))
            except sqlite3.IntegrityError as error:
                raise Conflict("There is already a library with this ID or name") from error
        self.open(library_id)
        return library

    def open(self, library_id: str) -> Database:
        """The file of a library, updated to the versions of the active plugins.

        Raises:
            NotFound: If there is no such library
            LibraryUnavailable: If the file cannot be opened or updated. Other libraries are not affected
        """
        with self._lock:
            database = self._open.get(library_id)
        if database is None:
            with self._database.read() as connection:
                known = connection.execute("SELECT 1 FROM libraries WHERE id = ?", (library_id,)).fetchone()
            if known is None:
                raise NotFound("There is no such library")
            with self._lock:
                database = self._open.setdefault(library_id, Database(self._path(library_id), self._migrations))
        try:
            database.migrate()
        except DatabaseError as error:
            logger.exception("Library '%s' is not available", library_id)
            raise LibraryUnavailable("This library cannot be opened at the moment") from error
        return database

    def delete(self, library_id: str) -> None:
        """Delete a library and its file."""
        with self._database.write() as connection:
            if not connection.execute("DELETE FROM libraries WHERE id = ?", (library_id,)).rowcount:
                raise NotFound("There is no such library")
        with self._lock:
            database = self._open.pop(library_id, None)
        if database is not None:
            database.close()
        for suffix in ("", "-wal", "-shm"):
            self._path(library_id).with_name(f"{library_id}.db{suffix}").unlink(missing_ok=True)

    def close(self, idle_for: float = IDLE_TIMEOUT) -> None:
        """Close the connections that were not used for some time.

        Args:
            idle_for: Seconds; 0 closes all
        """
        with self._lock:
            databases = list(self._open.values())
        for database in databases:
            database.close(idle_for)

    def _path(self, library_id: str) -> Path:
        return self._directory / f"{library_id}.db"
