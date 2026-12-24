"""SQLite files with their own connection pool and schema versions.

Each file has a version per component: the core and every plugin number their own migrations. The file is updated
when it is opened, so a plugin that is switched on later gets its tables then.
"""

import logging
import shutil
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

BUSY_TIMEOUT = 30.0
IDLE_TIMEOUT = 300.0


class DatabaseError(RuntimeError):
    """The file cannot be opened or updated."""


@dataclass(frozen=True)
class Migration:
    """One step from version `version - 1` to `version` of a component's tables."""

    component: str
    version: int
    apply: Callable[[sqlite3.Connection], None]


def sql(component: str, version: int, statements: str) -> Migration:
    """A migration that consists of SQL statements only. They may not contain semicolons in strings or triggers."""

    def apply(connection: sqlite3.Connection) -> None:
        # Not executescript(), which would commit the transaction of the migration
        for statement in statements.split(";"):
            if statement.strip():
                connection.execute(statement)

    return Migration(component, version, apply)


class Database:
    """One SQLite file. All methods can be used from any thread."""

    def __init__(self, path: Path, migrations: Callable[[], Sequence[Migration]]):
        """
        Args:
            path: The file; it is created on first use
            migrations: Returns the migrations that apply now. The result may change when plugins start or stop
        """
        self.path = path
        self._migrations = migrations
        self._applied: frozenset[tuple[str, int]] | None = None
        self._idle: list[tuple[sqlite3.Connection, float]] = []
        self._lock = threading.Lock()
        self._migration_lock = threading.Lock()
        # SQLite allows one writer at a time anyway. This one also stops them while the whole file is replaced
        self._write_lock = threading.RLock()

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        """A connection that cannot write. All its queries see the same state of the file."""
        with self._connection() as connection:
            connection.execute("PRAGMA query_only = ON")
            connection.execute("BEGIN")
            try:
                yield connection
            finally:
                connection.execute("ROLLBACK")
                connection.execute("PRAGMA query_only = OFF")

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """A connection in a write transaction, which is committed at the end or rolled back after an exception."""
        with self._write_lock, self._connection() as connection, self._transaction(connection):
            yield connection

    def migrate(self) -> None:
        """Create the file if necessary and apply the migrations that are missing.

        Raises:
            DatabaseError: If a migration fails, or if the file was written by a newer version. The file stays as it was
        """
        migrations = sorted(self._migrations(), key=lambda migration: (migration.component, migration.version))
        wanted = frozenset((migration.component, migration.version) for migration in migrations)
        with self._migration_lock:
            if self._applied is not None and wanted <= self._applied:
                return
            connection = self._connect()
            try:
                with self._transaction(connection):
                    self._apply(connection, migrations)
            except sqlite3.Error as error:
                raise DatabaseError(f"Cannot update {self.path.name}: {error}") from error
            finally:
                connection.close()
            self._applied = wanted | (self._applied or frozenset())

    def backup(self, target: Path) -> None:
        """Copy the file while it is in use."""
        with self._connection() as connection:
            copy = sqlite3.connect(target)
            try:
                connection.backup(copy)
            finally:
                copy.close()

    def replace(self, source: Path, adjust: Callable[[sqlite3.Connection, sqlite3.Connection], None]) -> None:
        """Take over the content of another file at once, while this one is in use.

        Args:
            source: Made with `backup()`. It is not changed, and can be older than the present versions
            adjust: Changes the new content before it is used. It receives connections to the present and the new content

        Raises:
            DatabaseError: If the other file is damaged or was written by a newer version. This one stays as it was
        """
        with self._write_lock:
            prepared = self.path.with_name(f"{self.path.name}.new")
            _remove(prepared)
            new = Database(prepared, self._migrations)
            try:
                shutil.copyfile(source, prepared)
                new.migrate()
                with self.read() as current, new.write() as connection:
                    if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                        raise DatabaseError(f"{source.name} is damaged")
                    # The new content can come in any order
                    connection.execute("PRAGMA defer_foreign_keys = ON")
                    adjust(current, connection)
                # Otherwise another thread could update the old content, and believe that the new one is up to date
                with self._migration_lock:
                    target = self._connect()
                    try:
                        with new._connection() as connection:
                            connection.backup(target)
                    finally:
                        target.close()
                    self._applied = None
            except (sqlite3.Error, OSError) as error:
                raise DatabaseError(f"Cannot replace {self.path.name}: {error}") from error
            finally:
                new.close()
                _remove(prepared)

    def close(self, idle_for: float = 0) -> None:
        """Close the connections that nobody uses.

        Args:
            idle_for: Keep those that were used in the last `idle_for` seconds
        """
        limit = time.monotonic() - idle_for
        with self._lock:
            old = [connection for connection, used in self._idle if used <= limit]
            self._idle = [entry for entry in self._idle if entry[1] > limit]
        for connection in old:
            connection.close()

    def _apply(self, connection: sqlite3.Connection, migrations: Sequence[Migration]) -> None:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_versions (component TEXT PRIMARY KEY, version INTEGER NOT NULL)"
        )
        versions: dict[str, int] = dict(connection.execute("SELECT component, version FROM schema_versions").fetchall())
        latest: dict[str, int] = {}
        for migration in migrations:
            expected = latest.get(migration.component, 0) + 1
            if migration.version != expected:
                raise DatabaseError(f"{migration.component}: migration {expected} is missing or defined twice")
            latest[migration.component] = migration.version
        for component, version in latest.items():
            if versions.get(component, 0) > version:
                raise DatabaseError(
                    f"{self.path.name} was written by a newer version of '{component}' ({versions[component]} > {version})"
                )
        for migration in migrations:
            if migration.version <= versions.get(migration.component, 0):
                continue
            logger.info("%s: updating '%s' to version %d", self.path.name, migration.component, migration.version)
            migration.apply(connection)
            connection.execute(
                "INSERT INTO schema_versions VALUES (?, ?) ON CONFLICT (component) DO UPDATE SET version = excluded.version",
                (migration.component, migration.version),
            )

    @contextmanager
    def _transaction(self, connection: sqlite3.Connection) -> Iterator[None]:
        connection.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            # SQLite has already rolled back after some errors, such as a full disk
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        connection.execute("COMMIT")

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        self.migrate()
        with self._lock:
            connection = self._idle.pop()[0] if self._idle else None
        if connection is None:
            connection = self._connect()
        try:
            yield connection
        except BaseException:
            # Its state is unknown after an error in the middle of a statement
            connection.close()
            raise
        with self._lock:
            self._idle.append((connection, time.monotonic()))

    def _connect(self) -> sqlite3.Connection:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # Transactions are started explicitly; the pool hands a connection to one thread at a time
            connection = sqlite3.connect(
                self.path, timeout=BUSY_TIMEOUT, isolation_level=None, check_same_thread=False, cached_statements=256
            )
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA synchronous = NORMAL")
            connection.execute("PRAGMA foreign_keys = ON")
        except (sqlite3.Error, OSError) as error:
            raise DatabaseError(f"Cannot open {self.path.name}: {error}") from error
        return connection


def _remove(path: Path) -> None:
    """Delete a database file with those that SQLite puts beside it."""
    for suffix in ("", "-wal", "-shm"):
        path.with_name(f"{path.name}{suffix}").unlink(missing_ok=True)
