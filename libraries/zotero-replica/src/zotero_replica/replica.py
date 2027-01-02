"""The local copy of a Zotero library: a SQLite file with all objects, and what is not uploaded yet.

It can be read and changed without a connection. `Synchronizer` exchanges the changes with Zotero.
"""

import json
import sqlite3
import threading
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from zotero_storage import is_key

from .errors import NotFound, ObjectChanged
from .model import Author, Authorship, Combine, Data, Json, Kind, differences, merge, new_key, now, parent_of

_SCHEMA_VERSION = 2

# `sequence` numbers the changes of this file, whoever made them. `version` is the one that Zotero has given
_SCHEMA = """
CREATE TABLE meta (name TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE objects (
    kind TEXT NOT NULL,
    key TEXT NOT NULL,
    version INTEGER NOT NULL,   -- 0: Zotero does not have it yet
    sequence INTEGER NOT NULL,
    synced INTEGER NOT NULL,    -- 0: there are changes that Zotero does not have yet
    parent TEXT,
    data TEXT NOT NULL,
    base TEXT,                  -- what Zotero has, if it is not synced
    problem TEXT NOT NULL DEFAULT '',  -- why Zotero has refused it
    PRIMARY KEY (kind, key)
);
CREATE INDEX objects_sequence ON objects (sequence);
CREATE INDEX objects_parent ON objects (kind, parent);
CREATE INDEX objects_changed ON objects (kind) WHERE NOT synced;
CREATE TABLE deleted (
    kind TEXT NOT NULL,
    key TEXT NOT NULL,
    version INTEGER NOT NULL,
    sequence INTEGER NOT NULL,
    pending INTEGER NOT NULL,   -- 1: Zotero does not know about it yet
    PRIMARY KEY (kind, key)
) WITHOUT ROWID;
CREATE TABLE conflicts (
    kind TEXT NOT NULL,
    key TEXT NOT NULL,
    version INTEGER NOT NULL,
    data TEXT,                  -- what Zotero has. NULL: it was deleted there
    fields TEXT NOT NULL,
    PRIMARY KEY (kind, key)
) WITHOUT ROWID;
CREATE TABLE settings (name TEXT PRIMARY KEY, data TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE files (
    key TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    md5 TEXT NOT NULL,
    mtime INTEGER NOT NULL,     -- milliseconds
    state TEXT NOT NULL,
    base_md5 TEXT NOT NULL,     -- the file that Zotero had when this one was added
    problem TEXT NOT NULL,
    tried REAL NOT NULL         -- time of the last attempt
) WITHOUT ROWID;
"""

_AUTHORS = """
CREATE TABLE authors (number INTEGER PRIMARY KEY, name TEXT NOT NULL, address TEXT NOT NULL);
CREATE TABLE authorships (      -- of items. Those without a row have to be fetched again
    key TEXT PRIMARY KEY,
    creator INTEGER,            -- NULL: not known
    editor INTEGER,
    edited TEXT NOT NULL
) WITHOUT ROWID;
"""
"""Added with version 2"""


@dataclass(frozen=True)
class Stored:
    """An object in the replica."""

    kind: Kind
    key: str
    sequence: int
    """Changes with every change of the object. State it when you change the object"""
    version: int
    synced: bool
    data: Data
    base: Data | None
    problem: str


@dataclass(frozen=True)
class Changes:
    """What has changed in the replica."""

    sequence: int
    """Ask with this number the next time"""
    changed: dict[Kind, list[Stored]]
    deleted: dict[Kind, list[str]]


@dataclass(frozen=True)
class Conflict:
    """An object that was changed here and in Zotero. It is not uploaded until somebody has decided."""

    kind: Kind
    key: str
    local: Data
    remote: Data | None
    """None: it was deleted in Zotero"""
    fields: tuple[str, ...]
    """The properties that both sides have changed"""


class Side(StrEnum):
    """Which version of an object to keep."""

    LOCAL = "local"
    REMOTE = "remote"


class FileState(StrEnum):
    """What is known about the file of an attachment."""

    STORED = "stored"
    """The storage has the same file as Zotero"""
    TO_UPLOAD = "to_upload"
    """The storage has a file that Zotero does not have yet"""
    FAILED = "failed"
    """The file could not be downloaded. The storage does not have it"""


@dataclass(frozen=True)
class FileRecord:
    """The file of an attachment."""

    key: str
    name: str
    md5: str
    mtime: int
    state: FileState
    base_md5: str = ""
    problem: str = ""
    tried: float = 0


@dataclass(frozen=True)
class Pending:
    """How much Zotero does not have yet."""

    objects: int
    files: int
    conflicts: int
    problems: tuple[str, ...] = field(default=())
    """Why Zotero has refused something, without repetitions"""


@dataclass(frozen=True)
class Rules:
    """How an application uses objects for something of its own, for example notes that belong to the data of an item."""

    is_part: Callable[[Data], bool] = lambda data: False
    """Whether an item is a part of the one above it, which then counts as changed together with it"""
    combine: Combine = lambda name, base, local, remote: None


class Replica:
    """The copy of one library. Can be used by several threads."""

    def __init__(self, path: Path, rules: Rules | None = None):
        """
        Args:
            path: The SQLite file. It is created if it does not exist
            rules: What the application does with some objects. Use the same whenever something is written
        """
        self._path = path
        self._rules = rules or Rules()
        self._lock = threading.RLock()
        self.syncing = threading.Lock()
        """Held by the `Synchronizer`, so that there is only one at a time"""
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > _SCHEMA_VERSION:
                raise ValueError("The replica was written by a newer version of this library")
            if version < _SCHEMA_VERSION:
                new = f"{'' if version else _SCHEMA} {_AUTHORS}"
                connection.executescript(f"BEGIN; {new} PRAGMA user_version = {_SCHEMA_VERSION}; COMMIT;")

    # Reading

    def get(self, kind: Kind, key: str) -> Stored | None:
        """An object, or None if there is none."""
        return self.get_many(kind, [key]).get(key)

    def get_many(self, kind: Kind, keys: Iterable[str]) -> dict[str, Stored]:
        """Objects by their keys. Those that do not exist are missing."""
        with self._connection() as connection:
            return Writer(connection, self._rules).get_many(kind, keys)

    def all(self, kind: Kind) -> list[Stored]:
        """All objects of a kind."""
        with self._connection() as connection:
            rows = connection.execute("SELECT * FROM objects WHERE kind = ? ORDER BY key", (kind,)).fetchall()
        return [_stored(row) for row in rows]

    def children(self, kind: Kind, key: str) -> list[Stored]:
        """The objects directly below another one."""
        with self._connection() as connection:
            rows = connection.execute("SELECT * FROM objects WHERE kind = ? AND parent = ?", (kind, key)).fetchall()
        return [_stored(row) for row in rows]

    def children_of(self, keys: Iterable[str], containing: str = "") -> dict[str, list[Stored]]:
        """See `Writer.children_of`."""
        with self._connection() as connection:
            return Writer(connection, self._rules).children_of(keys, containing)

    def changes(self, since: int) -> Changes:
        """What has changed after a sequence number, or everything after 0.

        Objects whose parent is not there yet are left out. They count as changed when it arrives.
        """
        with self._connection() as connection:
            connection.execute("BEGIN")
            writer = Writer(connection, self._rules)
            rows = connection.execute(
                "SELECT * FROM objects WHERE sequence > ? AND (parent IS NULL OR EXISTS (SELECT 1 FROM objects above WHERE above.kind = objects.kind AND above.key = objects.parent)) ORDER BY sequence, key",
                (since,),
            )
            changed: dict[Kind, list[Stored]] = {kind: [] for kind in Kind}
            for row in rows:
                changed[Kind(row["kind"])].append(_stored(row))
            deleted: dict[Kind, list[str]] = {kind: [] for kind in Kind}
            for row in connection.execute("SELECT kind, key FROM deleted WHERE sequence > ? ORDER BY key", (since,)):
                deleted[Kind(row["kind"])].append(row["key"])
            return Changes(writer.sequence(), changed, deleted)

    def authorships(self, keys: Iterable[str]) -> dict[str, Authorship]:
        """Who has created and changed items in Zotero, by their keys.

        What was changed here is not in it, because Zotero does not know for whom the key was used.
        """
        with self._connection() as connection:
            authors = {
                row["number"]: Author(row["number"], row["name"], row["address"])
                for row in connection.execute("SELECT * FROM authors")
            }
            rows = connection.execute(
                "SELECT * FROM authorships WHERE key IN (SELECT value FROM json_each(?))", (json.dumps(list(keys)),)
            ).fetchall()
        return {
            row["key"]: Authorship(authors.get(row["creator"]), authors.get(row["editor"]), row["edited"])
            for row in rows
        }

    def conflicts(self) -> list[Conflict]:
        """What somebody has to decide."""
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT conflicts.*, objects.data AS local FROM conflicts JOIN objects USING (kind, key) ORDER BY kind, key"
            ).fetchall()
        return [
            Conflict(
                Kind(row["kind"]),
                row["key"],
                json.loads(row["local"]),
                json.loads(row["data"]) if row["data"] else None,
                tuple(json.loads(row["fields"])),
            )
            for row in rows
        ]

    def pending(self) -> Pending:
        """How much is not synchronized yet."""

        def count(sql: str) -> int:
            return int(connection.execute(f"SELECT COUNT(*) FROM {sql}").fetchone()[0])

        with self._connection() as connection:
            problems = connection.execute(
                "SELECT DISTINCT problem FROM (SELECT problem FROM objects UNION SELECT problem FROM files) WHERE problem <> '' ORDER BY problem LIMIT 20"
            ).fetchall()
            return Pending(
                objects=count("objects WHERE NOT synced") + count("deleted WHERE pending"),
                files=count(f"files WHERE state = '{FileState.TO_UPLOAD}'"),
                conflicts=count("conflicts"),
                problems=tuple(row[0] for row in problems),
            )

    def setting(self, name: str) -> Json:
        """A setting of the library that Zotero synchronizes, for example `tagColors`."""
        with self._connection() as connection:
            row = connection.execute("SELECT data FROM settings WHERE name = ?", (name,)).fetchone()
        value: Json = json.loads(row[0]) if row else None
        return value

    def meta(self, name: str, default: str = "") -> str:
        """Something that the application has stored with the replica."""
        with self._connection() as connection:
            return Writer(connection, self._rules).meta(name, default)

    def files(self) -> dict[str, FileRecord]:
        """What is known about files, by the keys of the attachments."""
        with self._connection() as connection:
            return {row["key"]: _file(row) for row in connection.execute("SELECT * FROM files")}

    def file(self, key: str) -> FileRecord | None:
        """What is known about the file of an attachment."""
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM files WHERE key = ?", (key,)).fetchone()
        return _file(row) if row else None

    # Writing

    @contextmanager
    def writing(self) -> Iterator["Writer"]:
        """Change several things at once. If an error is raised, nothing is changed."""
        with self._lock, self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield Writer(connection, self._rules)
            except BaseException:
                connection.execute("ROLLBACK")
                raise
            connection.execute("COMMIT")

    def put(self, kind: Kind, data: Mapping[str, Json], expected: int | None = None) -> Stored:
        """Create or replace an object, see `Writer.put`."""
        with self.writing() as writer:
            return writer.put(kind, data, expected)

    def delete(self, kind: Kind, key: str, expected: int | None = None) -> list[str]:
        """Delete an object, see `Writer.delete`."""
        with self.writing() as writer:
            return writer.delete(kind, key, expected)

    def resolve(self, kind: Kind, key: str, keep: Side) -> None:
        """Decide a conflict.

        Raises:
            NotFound: If there is none, for example because somebody else has decided
        """
        with self.writing() as writer:
            writer.resolve(kind, key, keep)

    def set_meta(self, name: str, value: str) -> None:
        """Store something with the replica."""
        with self.writing() as writer:
            writer.set_meta(name, value)

    def compare_again(self) -> None:
        """Let the next synchronization compare all objects, for example because another key can see more of them."""
        self.set_meta("version", "0")

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._path, timeout=30, isolation_level=None)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA synchronous = NORMAL")
            yield connection
        finally:
            connection.close()


class Writer:
    """Changes a replica within a transaction, see `Replica.writing`."""

    def __init__(self, connection: sqlite3.Connection, rules: Rules):
        self._connection = connection
        self._rules = rules
        self._sequence: int | None = None

    # Versions

    def meta(self, name: str, default: str = "") -> str:
        """See `Replica.meta`."""
        row = self._connection.execute("SELECT value FROM meta WHERE name = ?", (name,)).fetchone()
        return str(row[0]) if row else default

    def set_meta(self, name: str, value: str) -> None:
        """See `Replica.set_meta`."""
        self._connection.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (name, value))

    def version(self) -> int:
        """The version of the library in Zotero up to which everything is known."""
        return int(self.meta("version", "0"))

    def sequence(self) -> int:
        """Number of the last change."""
        return int(self.meta("sequence", "0"))

    def _next(self) -> int:
        """The number for all changes of this transaction."""
        if self._sequence is None:
            self._sequence = self.sequence() + 1
            self.set_meta("sequence", str(self._sequence))
        return self._sequence

    # Changes of the application

    def get_many(self, kind: Kind, keys: Iterable[str]) -> dict[str, Stored]:
        """See `Replica.get_many`."""
        rows = self._connection.execute(
            "SELECT * FROM objects WHERE kind = ? AND key IN (SELECT value FROM json_each(?))",
            (kind, json.dumps(list(keys))),
        )
        return {row["key"]: _stored(row) for row in rows}

    def get(self, kind: Kind, key: str) -> Stored | None:
        """See `Replica.get`."""
        return self.get_many(kind, [key]).get(key)

    def children_of(self, keys: Iterable[str], containing: str = "") -> dict[str, list[Stored]]:
        """The notes and attachments of items, by the keys of the items. Items without any are missing.

        Args:
            keys: The items
            containing: Only those with this text somewhere, which must need no escaping in JSON
        """
        rows = self._connection.execute(
            "SELECT * FROM objects WHERE kind = 'item' AND parent IN (SELECT value FROM json_each(?)) AND instr(data, ?) ORDER BY key",
            (json.dumps(list(keys)), containing),
        )
        found: dict[str, list[Stored]] = {}
        for row in rows:
            found.setdefault(row["parent"], []).append(_stored(row))
        return found

    def touch(self, kind: Kind) -> None:
        """Let all objects of a kind count as changed, for example because the application reads more of them now."""
        self._touch(kind, "key <> ?", "")

    def put(self, kind: Kind, data: Mapping[str, Json], expected: int | None = None) -> Stored:
        """Create or replace an object. It is uploaded with the next synchronization.

        Args:
            kind: Kind of the object
            data: The complete object. Without `key`, it gets a new one
            expected: The sequence number that the change is based on, 0 for a new object. None: whatever is there

        Raises:
            ObjectChanged: If there is another sequence number
        """
        key = data.get("key") or new_key()
        if not isinstance(key, str) or not is_key(key):
            raise ValueError("The key of a Zotero object has eight letters and digits")
        old = self.get(kind, key)
        _check(old, expected)
        new: Data = {**{name: value for name, value in data.items() if name != "version"}, "key": key}
        changed = differences(old.data if old else {}, new)
        if old and not changed:
            return old
        if kind is Kind.ITEM:
            new.setdefault("dateAdded", now())
            if set(changed) - {"collections", "relations", "inPublications"} or not old:
                new["dateModified"] = now()
        base = None if old is None else old.data if old.synced else old.base
        version = old.version if old else self._forget_deletion(kind, key)
        self._store(kind, key, version, new, base, synced=False)
        if kind is Kind.COLLECTION and "deleted" in changed:
            self._touch_members(self._tree(kind, [key]))
        stored = self.get(kind, key)
        assert stored
        return stored

    def delete(self, kind: Kind, key: str, expected: int | None = None) -> list[str]:
        """Delete an object with everything below it, for good. For the trash, set `deleted` instead.

        Returns:
            The keys of all objects that are gone. Empty if there was none
        """
        old = self.get(kind, key)
        if old is None:
            return []
        _check(old, expected)
        return self._delete(kind, [key], pending=True)

    def resolve(self, kind: Kind, key: str, keep: Side) -> None:
        """See `Replica.resolve`."""
        row = self._connection.execute("SELECT * FROM conflicts WHERE kind = ? AND key = ?", (kind, key)).fetchone()
        if row is None:
            raise NotFound("This conflict does not exist any more")
        self._connection.execute("DELETE FROM conflicts WHERE kind = ? AND key = ?", (kind, key))
        stored = self.get(kind, key)
        assert stored
        if row["data"] is None:
            if keep is Side.REMOTE:
                self._delete(kind, [key], pending=False)
            else:
                # Zotero has also deleted what is below, so everything is created again
                for each in self.get_many(kind, self._tree(kind, [key])).values():
                    self._store(kind, each.key, 0, each.data, None, synced=False)
                    self._connection.execute(
                        "UPDATE files SET state = ?, base_md5 = '' WHERE key = ? AND state <> ?",
                        (FileState.TO_UPLOAD, each.key, FileState.FAILED),
                    )
        elif keep is Side.REMOTE:
            self._store(kind, key, row["version"], json.loads(row["data"]), None, synced=True)
        else:
            self._store(kind, key, row["version"], stored.data, json.loads(row["data"]), synced=False)

    # Changes that come from Zotero

    def apply(self, kind: Kind, objects: Iterable[Mapping[str, Json]], authorship: Authorship | None = None) -> None:
        """Take over objects from Zotero, with their `version`. Local changes are combined with them.

        Args:
            kind: Kind of the objects
            objects: What Zotero has
            authorship: Who has created and changed these items
        """
        for remote in objects:
            key, version = remote.get("key"), remote.get("version")
            if not isinstance(key, str) or not is_key(key) or not isinstance(version, int):
                continue
            data = {name: value for name, value in remote.items() if name != "version"}
            old = self.get(kind, key)
            if authorship:
                self._note_authorship(key, old, version, data, authorship)
                if old and old.version == version:
                    self._touch(kind, "key = ?", key)
                    continue
            if old is None:
                # Something that was deleted here and changed there comes back
                self._forget_deletion(kind, key)
                self._store(kind, key, version, data, None, synced=True)
                self._touch(kind, "parent = ?", key)
            elif old.synced:
                self._store(kind, key, version, data, None, synced=True)
            else:
                self._combine(old, version, data)
            before = old.data.get("deleted") if old else None
            if kind is Kind.COLLECTION and bool(before) != bool(data.get("deleted")):
                self._touch_members(self._tree(kind, [key]))

    def _note_authorship(self, key: str, old: Stored | None, version: int, data: Data, found: Authorship) -> None:
        editor, edited = found.editor, ""
        if old and old.version != version:
            # Somebody has just changed it. `dateModified` stays the same if for example only the folders have changed
            editor = found.editor or found.creator
            time = data.get("dateModified")
            edited = str(time) if time != (old.base or old.data).get("dateModified") else now()
        before = self._connection.execute("SELECT creator FROM authorships WHERE key = ?", (key,)).fetchone()
        # If nobody is known, the item was uploaded from here, and Zotero names the owner of the key
        creator = None if before and before["creator"] is None else found.creator
        for author in (creator, editor):
            if author:
                self._connection.execute(
                    "INSERT OR REPLACE INTO authors VALUES (?, ?, ?)", (author.number, author.name, author.address)
                )
        self._connection.execute(
            "INSERT OR REPLACE INTO authorships VALUES (?, ?, ?, ?)",
            (key, creator and creator.number, editor and editor.number, edited),
        )

    def without_authorship(self) -> list[str]:
        """The keys of the items in Zotero for which nobody has asked who has created them."""
        rows = self._connection.execute(
            "SELECT key FROM objects WHERE kind = ? AND version AND key NOT IN (SELECT key FROM authorships)",
            (Kind.ITEM,),
        )
        return [row["key"] for row in rows]

    def _combine(self, old: Stored, version: int, remote: Data) -> None:
        merged = merge(old.base or {}, old.data, remote, self._rules.combine)
        # Folders are not worth a question
        if merged.conflicts and old.kind is Kind.ITEM:
            self._connection.execute(
                "INSERT OR REPLACE INTO conflicts VALUES (?, ?, ?, ?, ?)",
                (old.kind, old.key, version, _dump(remote), json.dumps(merged.conflicts)),
            )
            return
        self._connection.execute("DELETE FROM conflicts WHERE kind = ? AND key = ?", (old.kind, old.key))
        data = {**merged.data, **{name: remote[name] for name in merged.conflicts if name in remote}}
        self._store(old.kind, old.key, version, data, remote, synced=not differences(data, remote))

    def apply_deletions(self, kind: Kind, keys: Sequence[str]) -> None:
        """Delete what was deleted in Zotero, unless there are local changes."""
        known = self.get_many(kind, keys)
        for key, stored in known.items():
            above = parent_of(kind, stored.data)
            if above in known:
                continue  # Goes with the one above
            tree = self.get_many(kind, self._tree(kind, [key]))
            if all(each.synced for each in tree.values()):
                self._delete(kind, [key], pending=False)
            elif kind is Kind.ITEM:
                self._connection.execute("INSERT OR REPLACE INTO conflicts VALUES (?, ?, 0, NULL, '[]')", (kind, key))
            else:
                for each in tree.values():
                    self._store(kind, each.key, 0, each.data, None, synced=False)
        self._forget_members(kind, keys)
        gone = [(kind, key) for key in keys]
        self._connection.executemany("UPDATE deleted SET pending = 0 WHERE kind = ? AND key = ?", gone)

    def uploaded(self, kind: Kind, sent: Data, version: int, data: Data) -> None:
        """Note that Zotero has accepted an object.

        Args:
            kind: Kind of the object
            sent: The complete object as it was when it was sent
            version: Its version in Zotero
            data: The object as Zotero has stored it, which may differ
        """
        key = str(sent["key"])
        old = self.get(kind, key)
        data = {name: value for name, value in data.items() if name != "version"}
        if old is None:
            # Deleted while it was being sent
            self._connection.execute(
                "UPDATE deleted SET version = ?, pending = 1 WHERE kind = ? AND key = ?", (version, kind, key)
            )
            return
        if kind is Kind.ITEM:
            # Zotero names the owner of the key, whoever has changed the item here
            self._connection.execute("INSERT OR IGNORE INTO authorships VALUES (?, NULL, NULL, '')", (key,))
        # After a change of the type, Zotero may still have fields that are empty here
        left = old.base is not None and old.base.get("itemType") != data.get("itemType")
        is_same = old.data == sent and not (left and set(differences(sent, data)) - sent.keys())
        if is_same:
            visible = differences(old.data, data) or old.data.get("dateModified") != data.get("dateModified")
            self._store(kind, key, version, data, None, synced=True, sequence=None if visible else old.sequence)
        else:
            self._store(kind, key, version, old.data, data, synced=False, sequence=old.sequence)

    def set_problem(self, kind: Kind, key: str, problem: str) -> None:
        """Note why Zotero has refused an object. It is tried again with the next synchronization."""
        self._connection.execute("UPDATE objects SET problem = ? WHERE kind = ? AND key = ?", (problem, kind, key))

    def deletions_sent(self, kind: Kind, keys: Sequence[str]) -> None:
        """Note that Zotero has deleted objects."""
        self._connection.executemany(
            "UPDATE deleted SET pending = 0 WHERE kind = ? AND key = ?", [(kind, key) for key in keys]
        )
        self._forget_members(kind, keys)

    def put_settings(self, settings: Mapping[str, Json]) -> None:
        """Take over settings from Zotero."""
        self._connection.executemany(
            "INSERT OR REPLACE INTO settings VALUES (?, ?)", [(name, _dump(data)) for name, data in settings.items()]
        )

    def delete_settings(self, names: Iterable[str]) -> None:
        """Forget settings that were deleted in Zotero."""
        self._connection.executemany("DELETE FROM settings WHERE name = ?", [(name,) for name in names])

    # What is left to do

    def versions(self, kind: Kind) -> dict[str, int]:
        """The versions of all objects that Zotero has, also those whose deletion it does not know yet."""
        return dict(
            self._connection.execute(
                "SELECT key, version FROM objects WHERE kind = :kind AND version UNION ALL SELECT key, version FROM deleted WHERE kind = :kind AND pending",
                {"kind": kind},
            ).fetchall()
        )

    def to_upload(self, kind: Kind) -> list[Stored]:
        """Objects with changes, those above others first. Without conflicts and what is below them."""
        blocked = [row[0] for row in self._connection.execute("SELECT key FROM conflicts WHERE kind = ?", (kind,))]
        below = set(self._tree(kind, blocked))
        rows = self._connection.execute("SELECT * FROM objects WHERE kind = ? AND NOT synced", (kind,)).fetchall()
        waiting = {row["key"]: _stored(row) for row in rows if row["key"] not in below}

        def depth(stored: Stored) -> int:
            above, steps = parent_of(kind, stored.data), 0
            while above in waiting and steps < len(waiting):
                above, steps = parent_of(kind, waiting[above].data), steps + 1
            return steps

        return sorted(waiting.values(), key=lambda stored: (depth(stored), stored.key))

    def to_delete(self, kind: Kind) -> list[str]:
        """Objects that Zotero has to delete."""
        rows = self._connection.execute("SELECT key FROM deleted WHERE kind = ? AND pending ORDER BY key", (kind,))
        return [row[0] for row in rows]

    # Files

    def put_file(self, record: FileRecord) -> None:
        """Note something about a file."""
        self._connection.execute(
            "INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                record.key,
                record.name,
                record.md5,
                record.mtime,
                record.state,
                record.base_md5,
                record.problem,
                record.tried,
            ),
        )

    def delete_file(self, key: str) -> None:
        """Forget a file."""
        self._connection.execute("DELETE FROM files WHERE key = ?", (key,))

    def forget_files(self) -> None:
        """Forget what the storage has, because it is another one now. Files that wait for their upload stay noted."""
        self._connection.execute("DELETE FROM files WHERE state <> ?", (FileState.TO_UPLOAD,))

    # Helpers

    def _store(
        self,
        kind: Kind,
        key: str,
        version: int,
        data: Mapping[str, Json],
        base: Mapping[str, Json] | None,
        *,
        synced: bool,
        sequence: int | None = None,
    ) -> None:
        if sequence is None and data.get("itemType") in ("note", "attachment"):
            old = self.get(kind, key)
            self._touch_whole(kind, [each for each in (data, old.data if old else None) if each])
        self._connection.execute(
            "INSERT OR REPLACE INTO objects (kind, key, version, sequence, synced, parent, data, base) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                kind,
                key,
                version,
                self._next() if sequence is None else sequence,
                synced,
                parent_of(kind, data),
                _dump(data),
                None if synced or base is None else _dump(base),
            ),
        )

    def _delete(self, kind: Kind, keys: Sequence[str], *, pending: bool) -> list[str]:
        gone = self._tree(kind, keys)
        self._touch_whole(kind, [each.data for each in self.get_many(kind, gone).values()])
        self._connection.executemany(
            "INSERT OR REPLACE INTO deleted SELECT kind, key, version, ?, ? AND version FROM objects WHERE kind = ? AND key = ?",
            [(self._next(), pending, kind, key) for key in gone],
        )
        for table in ("objects", "conflicts"):
            self._connection.executemany(
                f"DELETE FROM {table} WHERE kind = ? AND key = ?", [(kind, key) for key in gone]
            )
        if kind is Kind.ITEM:
            self._connection.executemany("DELETE FROM authorships WHERE key = ?", [(key,) for key in gone])
        if kind is Kind.COLLECTION:
            self._leave(gone)
        return gone

    def _forget_members(self, kind: Kind, keys: Sequence[str]) -> None:
        """Take items out of collections that Zotero does not have any more.

        This is necessary although they were taken out when the collection was deleted here: somebody can have changed
        such an item in Zotero before the deletion arrived there, and then it was fetched with the collection.
        """
        if kind is Kind.COLLECTION:
            present = self.get_many(kind, keys)
            self._leave([key for key in keys if key not in present])

    def _leave(self, collections: Sequence[str]) -> None:
        """Take all items out of collections that are gone. Zotero does the same, so this is not a change."""
        for item in self._members(collections):
            for column in ("data", "base"):
                data = item.data if column == "data" else item.base
                if data is not None:
                    old = data.get("collections")
                    kept: list[Json] = (
                        [each for each in old if each not in collections] if isinstance(old, list) else []
                    )
                    self._connection.execute(
                        f"UPDATE objects SET {column} = ? WHERE kind = ? AND key = ?",
                        (_dump({**data, "collections": kept}), Kind.ITEM, item.key),
                    )

    def _members(self, collections: Sequence[str]) -> list[Stored]:
        rows = self._connection.execute(
            "SELECT * FROM objects WHERE kind = 'item' AND EXISTS (SELECT 1 FROM json_each(objects.data, '$.collections') WHERE value IN (SELECT value FROM json_each(?)))",
            (json.dumps(list(collections)),),
        )
        return [_stored(row) for row in rows]

    def _touch_members(self, collections: Sequence[str]) -> None:
        """Items count as changed if their collection, or one above it, was put into the trash or taken out of it."""
        for item in self._members(collections):
            self._touch(Kind.ITEM, "key = ?", item.key)

    def _touch_whole(self, kind: Kind, parts: Iterable[Mapping[str, Json]]) -> None:
        """An item counts as changed together with its parts, see `Rules.is_part`."""
        if kind is Kind.ITEM:
            for above in {parent_of(kind, data) for data in parts if self._rules.is_part(dict(data))}:
                if above:
                    self._touch(kind, "key = ?", above)

    def _touch(self, kind: Kind, condition: str, value: str) -> None:
        found = self._connection.execute(f"SELECT 1 FROM objects WHERE kind = ? AND {condition}", (kind, value))
        if found.fetchone():
            self._connection.execute(
                f"UPDATE objects SET sequence = ? WHERE kind = ? AND {condition}", (self._next(), kind, value)
            )

    def _tree(self, kind: Kind, keys: Sequence[str]) -> list[str]:
        rows = self._connection.execute(
            "WITH RECURSIVE tree (key) AS (SELECT value FROM json_each(:keys) UNION SELECT objects.key FROM objects JOIN tree ON objects.parent = tree.key WHERE objects.kind = :kind) SELECT key FROM tree",
            {"keys": json.dumps(list(keys)), "kind": kind},
        )
        return [row[0] for row in rows]

    def _forget_deletion(self, kind: Kind, key: str) -> int:
        """Take back a deletion, and return the version that Zotero has, or 0."""
        row = self._connection.execute(
            "SELECT version FROM deleted WHERE kind = ? AND key = ? AND pending", (kind, key)
        ).fetchone()
        self._connection.execute("DELETE FROM deleted WHERE kind = ? AND key = ?", (kind, key))
        return int(row[0]) if row else 0


def _check(old: Stored | None, expected: int | None) -> None:
    if expected is not None and expected != (old.sequence if old else 0):
        raise ObjectChanged("Somebody else has changed this in the meantime")


def _dump(data: Json | Mapping[str, Json]) -> str:
    return json.dumps(data, ensure_ascii=False)


def _stored(row: sqlite3.Row) -> Stored:
    return Stored(
        kind=Kind(row["kind"]),
        key=row["key"],
        sequence=row["sequence"],
        version=row["version"],
        synced=bool(row["synced"]),
        data=json.loads(row["data"]),
        base=json.loads(row["base"]) if row["base"] else None,
        problem=row["problem"],
    )


def _file(row: sqlite3.Row) -> FileRecord:
    return FileRecord(**{**dict(row), "state": FileState(row["state"])})
