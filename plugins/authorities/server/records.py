"""What was fetched from the authority files, in a file of its own that all libraries share."""

import json
import sqlite3
import time
from collections.abc import Iterable, Sequence
from pathlib import Path

from bibliograph.plugin_api import AuthorityRecord, Database, Entity, Statement, sql
from pydantic import TypeAdapter

DAY = 86_400.0
KEEP = 90 * DAY
"""After this time, a record is fetched again when somebody needs it"""
KEEP_MISSING = 30 * DAY
FIRST_RETRY = 3600.0
LAST_RETRY = 7 * DAY

_TABLES = """
CREATE TABLE records (
    pid TEXT PRIMARY KEY,
    kind TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL DEFAULT '',  -- empty: not known yet
    note TEXT NOT NULL DEFAULT '',
    wanted INTEGER NOT NULL DEFAULT 0,  -- an item contains it
    due REAL NOT NULL DEFAULT 0,  -- when to fetch it, if it is wanted
    attempts INTEGER NOT NULL DEFAULT 0
) WITHOUT ROWID;
CREATE INDEX records_due ON records (due) WHERE wanted;
CREATE TABLE equivalents (
    pid TEXT NOT NULL,
    other TEXT NOT NULL,
    PRIMARY KEY (pid, other)
) WITHOUT ROWID;
CREATE INDEX equivalents_other ON equivalents (other)
"""

_RENEW_NOTES = "UPDATE records SET due = 0 WHERE pid LIKE 'https://orcid.org/%' AND note = ''"
"""Entries of ORCID were fetched without their institutions before"""

_FACTS = """
ALTER TABLE records ADD COLUMN facts TEXT NOT NULL DEFAULT '[]';
UPDATE records SET due = 0 WHERE name <> '' AND pid NOT LIKE 'urn:%'
"""
"""Entries were fetched without facts before. Journals have none"""

_ASK_GND_AGAIN = "UPDATE records SET due = 0, attempts = 0 WHERE pid LIKE 'https://d-nb.info/gnd/%'"
"""The service that was asked before did not answer"""

_STATEMENTS = TypeAdapter(list[Statement])

_LIST = "(SELECT value FROM json_each(?))"


class Records:
    """The file."""

    def __init__(self, path: Path):
        self._database = Database(
            path,
            lambda: [
                sql("authorities", 1, _TABLES),
                sql("authorities", 2, _RENEW_NOTES),
                sql("authorities", 3, _FACTS),
                sql("authorities", 4, _ASK_GND_AGAIN),
            ],
        )

    def close(self) -> None:
        """Close all connections."""
        self._database.close()

    def names(self, pids: Iterable[str]) -> dict[str, Entity]:
        """The records that are known."""
        with self._database.read() as connection:
            rows = connection.execute(
                f"SELECT pid, kind, name, note FROM records WHERE name <> '' AND pid IN {_LIST}",
                (json.dumps(list(pids)),),
            ).fetchall()
        return {row["pid"]: Entity(**row) for row in rows}

    def facts(self, pids: Iterable[str]) -> dict[str, list[Statement]]:
        """What the authority files say, for those entries about which they say anything."""
        with self._database.read() as connection:
            rows = connection.execute(
                f"SELECT pid, facts FROM records WHERE facts <> '[]' AND pid IN {_LIST}", (json.dumps(list(pids)),)
            ).fetchall()
        return {row["pid"]: _STATEMENTS.validate_json(row["facts"]) for row in rows}

    def is_current(self, pid: str) -> bool:
        """Whether the authority file was asked for the identifier, and need not be asked again yet."""
        with self._database.read() as connection:
            row = connection.execute("SELECT due, attempts FROM records WHERE pid = ?", (pid,)).fetchone()
        return bool(row and row["due"] > time.time() and not row["attempts"])

    def want(self, pids: Sequence[str]) -> bool:
        """Remember that items contain these, and return whether any of them has to be fetched."""
        wanted = json.dumps(list(pids))
        with self._database.read() as connection:
            known = {
                row["pid"]: row["due"]
                for row in connection.execute(
                    f"SELECT pid, due FROM records WHERE wanted AND pid IN {_LIST}", (wanted,)
                )
            }
        if known.keys() < set(pids):
            with self._database.write() as connection:
                connection.executemany(
                    "INSERT INTO records (pid, wanted) VALUES (?, 1) ON CONFLICT (pid) DO UPDATE SET wanted = 1",
                    [(pid,) for pid in pids if pid not in known],
                )
        now = time.time()
        return any(known.get(pid, 0) <= now for pid in pids)

    def next(self, prefixes: Iterable[str]) -> str | None:
        """An identifier that has to be fetched now.

        Args:
            prefixes: How the identifiers of the files begin that can be asked at the moment. The others wait
        """
        with self._database.read() as connection:
            row = connection.execute(
                f"SELECT pid FROM records WHERE wanted AND due <= ? AND EXISTS (SELECT 1 FROM {_LIST} WHERE substr(pid, 1, length(value)) = value) ORDER BY due, pid LIMIT 1",
                (time.time(), json.dumps(list(prefixes))),
            ).fetchone()
        return row["pid"] if row else None

    def put(self, record: AuthorityRecord, *, complete: bool) -> bool:
        """Store a record and return whether the name or the facts are new.

        Args:
            record: What a service has answered
            complete: False for results of a search, which are fetched once more if an item contains them
        """
        facts = _STATEMENTS.dump_json(record.facts, exclude_defaults=True).decode()
        with self._database.write() as connection:
            old = connection.execute("SELECT name, facts FROM records WHERE pid = ?", (record.pid,)).fetchone()
            connection.execute(
                "INSERT INTO records (pid, kind, name, note, facts) VALUES (:pid, :kind, :name, :note, :facts) ON CONFLICT (pid) DO UPDATE SET kind = excluded.kind, name = excluded.name, note = excluded.note, facts = excluded.facts",
                {"pid": record.pid, "kind": record.kind, "name": record.name, "note": record.note, "facts": facts},
            )
            if complete:
                self._postpone(connection, record.pid, KEEP, 0)
                connection.execute("DELETE FROM equivalents WHERE pid = ?", (record.pid,))
                connection.executemany(
                    "INSERT OR IGNORE INTO equivalents VALUES (?, ?)",
                    [(record.pid, other) for other in record.equivalents if other != record.pid],
                )
        return old is None or old["name"] != record.name or old["facts"] != facts

    def miss(self, pid: str) -> None:
        """The authority file does not know the identifier, or not any more. A name that is known stays."""
        with self._database.write() as connection:
            self._postpone(connection, pid, KEEP_MISSING, 0)

    def retry_later(self, pid: str) -> None:
        """The service did not answer. The time doubles with each attempt."""
        with self._database.write() as connection:
            attempts = connection.execute("SELECT attempts FROM records WHERE pid = ?", (pid,)).fetchone()["attempts"]
            self._postpone(connection, pid, min(FIRST_RETRY * 2 ** min(attempts, 20), LAST_RETRY), attempts + 1)

    def retry_now(self, prefix: str) -> None:
        """Do not wait any longer with identifiers that begin like this, because another service is asked now."""
        with self._database.write() as connection:
            connection.execute(
                "UPDATE records SET due = 0, attempts = 0 WHERE attempts AND substr(pid, 1, length(:prefix)) = :prefix",
                {"prefix": prefix},
            )

    def equivalents(self, pid: str) -> list[str]:
        """The identifier and those that a record connects with it directly.

        Not those of the others in turn: one mistake in an authority file would then join many persons.
        """
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT other FROM equivalents WHERE pid = :pid UNION SELECT pid FROM equivalents WHERE other = :pid",
                {"pid": pid},
            ).fetchall()
        return [pid, *(row[0] for row in rows)]

    @staticmethod
    def _postpone(connection: sqlite3.Connection, pid: str, seconds: float, attempts: int) -> None:
        connection.execute(
            "UPDATE records SET due = ?, attempts = ? WHERE pid = ?", (time.time() + seconds, attempts, pid)
        )
