"""The list of libraries and their files. The core knows nothing about the content of a library."""

import itertools
import logging
import re
import sqlite3
import threading
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from bibliograph.access import User
from bibliograph.database import IDLE_TIMEOUT, Database, DatabaseError, Migration
from bibliograph.errors import Conflict, InvalidRequest, LibraryUnavailable, NotFound
from bibliograph.events import Event

logger = logging.getLogger(__name__)

# IDs are file names
VALID_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
_ID_LETTERS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789")


LOCAL = "local"


@dataclass(frozen=True)
class Library:
    """One bibliographic database."""

    id: str
    name: str
    kind: str = LOCAL
    """Which provider the content belongs to, see `LibraryProvider`. `LOCAL` if it exists only in the library's file"""
    admin_only: bool = False
    """Only administrators can open it, and it belongs to no project, see `Access.libraries`"""


class LibraryDeleted(Event):
    """A library was deleted. Plugins delete what they have stored for it outside of its file."""

    library: str
    forever: bool = False
    """Whether not even snapshots may stay, from which an administrator could bring it back"""


class LibrariesChanged(Event):
    """Libraries were added or belong to other projects. Emit it after such a change, so that the users see it."""


class Libraries:
    """Creates, opens and deletes libraries. Whether a user may do that is checked by the caller, see `Access`."""

    def __init__(
        self,
        database: Database,
        directory: Path,
        migrations: Callable[[], Sequence[Migration]],
        deleted: Callable[[str, bool], None] = lambda library_id, forever: None,
    ):
        """
        Args:
            database: `app.db`, which contains the list
            directory: Where the files are
            migrations: Returns the migrations that the active plugins have for library files
            deleted: Called with the ID of a library that was deleted, and whether its snapshots go too
        """
        self._database = database
        self._directory = directory
        self._migrations = migrations
        self._deleted = deleted
        self._open: dict[str, Database] = {}
        self._lock = threading.Lock()

    def list(self) -> list[Library]:
        """All libraries, sorted by name."""
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT id, name, kind, admin_only FROM libraries ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [_library(row) for row in rows]

    def get(self, library_id: str) -> Library:
        """A library by its ID."""
        with self._database.read() as connection:
            row = connection.execute(
                "SELECT id, name, kind, admin_only FROM libraries WHERE id = ?", (library_id,)
            ).fetchone()
        if row is None:
            raise NotFound("There is no such library")
        return _library(row)

    def add(
        self, library_id: str, name: str, kind: str = LOCAL, *, admin_only: bool = False, owner: str | None = None
    ) -> Library:
        """Create an empty library.

        Args:
            library_id: Permanent ID and name of the file: lower-case letters, digits, `-` and `_`
            name: Name for the users
            kind: Which provider the content belongs to. It cannot be changed
            admin_only: Only administrators can open it
            owner: ID of the user to whom it belongs, None if it is reached only through projects
        """
        if not VALID_ID.fullmatch(library_id):
            raise InvalidRequest("The ID may contain only lower-case letters, digits, '-' and '_'")
        if admin_only and owner is not None:
            raise InvalidRequest("A library for administrators has no owner")
        library = Library(library_id, name.strip() or library_id, kind, admin_only)
        if self._path(library_id).exists():
            raise Conflict(f"There is already a file for a library '{library_id}'")
        with self._database.write() as connection:
            try:
                connection.execute(
                    "INSERT INTO libraries (id, name, kind, admin_only, owner) VALUES (?, ?, ?, ?, ?)",
                    (library.id, library.name, library.kind, library.admin_only, owner),
                )
            except sqlite3.IntegrityError as error:
                raise Conflict("There is already a library with this ID") from error
            connection.execute("INSERT OR IGNORE INTO used_library_ids VALUES (?)", (library.id,))
        self.open(library_id)
        return library

    def add_for(self, owner: User, name: str, kind: str = LOCAL) -> Library:
        """Create a library that belongs to a user. Its ID is made from the name, with a number if it was used before.

        Whether the user may do that is checked by `Access.require_creator`. Emit `LibrariesChanged` afterwards.
        """
        if not name.strip():
            raise InvalidRequest("The name is empty")
        beginning = _id_from(name)
        with self._database.read() as connection:
            used = {row["id"] for row in connection.execute("SELECT id FROM used_library_ids")}
        for number in itertools.count(1):
            library_id = beginning if number == 1 else f"{beginning}-{number}"
            if library_id in used:
                continue
            try:
                return self.add(library_id, name, kind, owner=owner.id)
            except Conflict:
                # Somebody else was faster, or there is a file without a library
                continue
        raise AssertionError

    def rename(self, library_id: str, name: str) -> None:
        """Change the name that the users see. Several libraries can have the same name."""
        if not name.strip():
            raise InvalidRequest("The name is empty")
        with self._database.write() as connection:
            changed = connection.execute("UPDATE libraries SET name = ? WHERE id = ?", (name.strip(), library_id))
            if not changed.rowcount:
                raise NotFound("There is no such library")

    def open(self, library_id: str) -> Database:
        """The file of a library, updated to the versions of the active plugins.

        Raises:
            NotFound: If there is no such library
            LibraryUnavailable: If the file cannot be opened or updated. Other libraries are not affected
        """
        with self._lock:
            database = self._open.get(library_id)
        if database is None:
            self.get(library_id)
            with self._lock:
                database = self._open.setdefault(library_id, Database(self._path(library_id), self._migrations))
        try:
            database.migrate()
        except DatabaseError as error:
            logger.exception("Library '%s' is not available", library_id)
            raise LibraryUnavailable("This library cannot be opened at the moment") from error
        return database

    def replace(
        self, library_id: str, source: Path, adjust: Callable[[sqlite3.Connection, sqlite3.Connection], None]
    ) -> None:
        """Take over the content of another file, see `Database.replace`. Let every `RestoreStep` adjust it.

        Raises:
            InvalidRequest: If the other file cannot be used. The library stays as it was
        """
        try:
            self.open(library_id).replace(source, adjust)
        except DatabaseError as error:
            logger.exception("Library '%s' cannot be replaced", library_id)
            raise InvalidRequest("This older content cannot be used. The library has not changed") from error

    def delete(self, library_id: str, *, forever: bool = False) -> None:
        """Delete a library and its file.

        Args:
            library_id: The library
            forever: Whether its snapshots are deleted too, for a library that nobody will want back
        """
        with self._database.write() as connection:
            if not connection.execute("DELETE FROM libraries WHERE id = ?", (library_id,)).rowcount:
                raise NotFound("There is no such library")
        with self._lock:
            database = self._open.pop(library_id, None)
        if database is not None:
            database.close()
        for suffix in ("", "-wal", "-shm"):
            self._path(library_id).with_name(f"{library_id}.db{suffix}").unlink(missing_ok=True)
        self._deleted(library_id, forever)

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


def _id_from(name: str) -> str:
    """The beginning of an ID: the letters of a name without accents, with hyphens between the words."""
    plain = unicodedata.normalize("NFKD", name.replace("ß", "ss")).lower()
    letters = "".join(letter if letter in _ID_LETTERS else " " for letter in plain if not unicodedata.combining(letter))
    # Space for a number. Names in other scripts have none of these letters
    return "-".join(letters.split())[:50].strip("-") or "library"


def _library(row: sqlite3.Row) -> Library:
    return Library(row["id"], row["name"], row["kind"], bool(row["admin_only"]))
