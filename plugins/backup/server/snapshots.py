"""Files with copies of a database."""

import hashlib
import os
import sqlite3
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from bibliograph.plugin_api import Database, NotFound
from pydantic import BaseModel

_TIME = "%Y%m%dT%H%M%S%fZ"


class Reason(StrEnum):
    """Why there is a snapshot."""

    MANUAL = "manual"
    AUTOMATIC = "automatic"
    BEFORE_RESTORE = "before-restore"


class Snapshot(BaseModel):
    """A copy of a database."""

    id: str
    created: datetime
    reason: Reason
    size: int
    """In bytes"""


class Snapshots:
    """The snapshots of one database, as files in a directory of their own.

    The names of the files contain everything that is known about them, so administrators can add, move and delete them.
    """

    def __init__(self, directory: Path, now: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self._directory = directory
        self._now = now

    def list(self) -> list[Snapshot]:
        """All snapshots, the newest first."""
        found = [snapshot for file in self._directory.glob("*.db") if (snapshot := _describe(file))]
        return sorted(found, key=lambda snapshot: snapshot.created, reverse=True)

    def file(self, snapshot_id: str) -> Path:
        """The file of a snapshot."""
        if all(snapshot.id != snapshot_id for snapshot in self.list()):
            raise NotFound("This snapshot does not exist any more")
        return self._directory / f"{snapshot_id}.db"

    def read_all(self) -> Iterator[sqlite3.Connection]:
        """Open all snapshots one after the other, to read."""
        for snapshot in self.list():
            file = self._directory / f"{snapshot.id}.db"
            connection = sqlite3.connect(f"{file.absolute().as_uri()}?mode=ro&immutable=1", uri=True)
            try:
                yield connection
            finally:
                connection.close()

    def create(self, database: Database, reason: Reason, *, only_changed: bool = False) -> Snapshot | None:
        """Copy a database.

        Args:
            database: What to copy
            reason: Why
            only_changed: Create nothing and return None if the last snapshot has the same content
        """
        self._directory.mkdir(parents=True, exist_ok=True)
        # Others see the file only when it is complete
        unfinished = self._directory / f"{os.getpid()}.unfinished"
        unfinished.unlink(missing_ok=True)
        try:
            database.backup(unfinished)
            last = next(iter(self.list()), None)
            if only_changed and last and _hash(self.file(last.id)) == _hash(unfinished):
                return None
            file = self._directory / f"{self._now().strftime(_TIME)}-{reason}.db"
            unfinished.rename(file)
        finally:
            unfinished.unlink(missing_ok=True)
        return _describe(file)

    def delete(self, snapshot_id: str) -> None:
        """Delete a snapshot."""
        self.file(snapshot_id).unlink(missing_ok=True)

    def thin_out(self, reason: Reason, keep: int) -> None:
        """Delete all but the newest snapshots that were made for a reason."""
        for snapshot in [each for each in self.list() if each.reason is reason][keep:]:
            self.delete(snapshot.id)


def _describe(file: Path) -> Snapshot | None:
    time, _, reason = file.stem.partition("-")
    try:
        created = datetime.strptime(time, _TIME).replace(tzinfo=UTC)
        return Snapshot(id=file.stem, created=created, reason=Reason(reason), size=file.stat().st_size)
    except (ValueError, FileNotFoundError):
        return None


def _hash(file: Path) -> bytes:
    with file.open("rb") as content:
        return hashlib.file_digest(content, "sha256").digest()
