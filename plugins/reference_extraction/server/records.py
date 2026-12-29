"""The records of cited publications in databases: what was asked, what was found, and what users have decided.

Everything belongs to an entry of the library "Cited references", so it counts for all items that cite the publication.
"""

import json
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from bibliograph.plugin_api import (
    Item,
    ItemChange,
    LibraryContent,
    NotFound,
    PluginContext,
    PublicationIndexes,
    RecordDatabase,
    RecordFinder,
    RecordKeeper,
    RecordState,
    RecordSuggestion,
    Schema,
    Status,
    adapt,
    publication_of,
)
from pydantic import TypeAdapter

from .archive import Archive, as_item

ASK_AGAIN = timedelta(days=90)
"""After this time, a database can have what it did not have before"""
_LIST = "(SELECT value FROM json_each(?))"
_SUGGESTIONS = TypeAdapter(list[RecordSuggestion])


@dataclass(frozen=True)
class Record:
    """The record from which an entry has its data."""

    database: str
    """Its name"""
    address: str
    page: str


@dataclass
class Known:
    """What is known about one entry."""

    record: Record | None = None
    found: dict[str, list[RecordSuggestion]] = field(default_factory=dict)
    """By the ID of the database. Only databases whose answer is still valid"""
    rejected: set[str] = field(default_factory=set)
    """Addresses of records that are something else"""


class Records:
    """Stores what is known, and gives entries the data of their records."""

    def __init__(self, context: PluginContext, archive: Archive, indexes: PublicationIndexes):
        self._context = context
        self._archive = archive
        self._indexes = indexes

    # Databases

    def finder(self) -> RecordFinder | None:
        """Asks the databases. None if no plugin does it."""
        return next(iter(self._context.services(RecordFinder)), None)

    def databases(self) -> Sequence[RecordDatabase]:
        """Those that are asked, in their order."""
        finder = self.finder()
        return finder.databases() if finder else ()

    # Reading

    def known(self, entries: Iterable[str]) -> dict[str, Known]:
        """What is known about entries. All of them are in the result."""
        found = {entry: Known() for entry in entries}
        if not found or not (own := self._archive.library):
            return found
        wanted = (json.dumps(list(found)),)
        with self._context.libraries.open(own).read() as connection:

            def rows(table: str) -> list[sqlite3.Row]:
                return connection.execute(
                    f"SELECT * FROM reference_extraction_{table} WHERE entry IN {_LIST}", wanted
                ).fetchall()

            for row in rows("records"):
                found[row["entry"]].record = Record(row["database"], row["address"], row["page"])
            for row in rows("rejections"):
                found[row["entry"]].rejected.add(row["address"])
            for row in rows("searches"):
                suggestions = _SUGGESTIONS.validate_json(row["found"])
                if suggestions or datetime.fromisoformat(row["asked"]) + ASK_AGAIN > datetime.now(UTC):
                    found[row["entry"]].found[row["database"]] = suggestions
        return found

    def states(self, entries: Mapping[str, Item], schema: Schema) -> dict[str, tuple[RecordState, Record | None]]:
        """What users see of entries, with the record that they have their data from."""
        finder = self.finder()
        databases = finder.databases() if finder else ()

        def state(entry: str, known: Known) -> RecordState:
            if known.record:
                return RecordState.FOUND
            if finder is None or not databases:
                return RecordState.OPEN
            if suggestions(known, databases):
                return RecordState.SUGGESTED
            if not finder.can_find(entries[entry], schema):
                return RecordState.UNSEARCHABLE
            is_done = all(database.id in known.found for database in databases)
            return RecordState.MISSING if is_done else RecordState.OPEN

        return {entry: (state(entry, known), known.record) for entry, known in self.known(entries).items()}

    # Writing

    def remember(self, entry: str, database: str, found: Sequence[RecordSuggestion]) -> None:
        """Store what a database has answered, unless the entry was deleted or joined with another one in the meantime."""
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._write() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO reference_extraction_searches (entry, database, asked, found)
                SELECT ?, ?, ?, ? WHERE EXISTS (SELECT * FROM reference_extraction_citations WHERE entry = ?)
                """,
                (entry, database, now, _SUGGESTIONS.dump_json(list(found)).decode(), entry),
            )

    def reject(self, entry: str, addresses: Iterable[str]) -> None:
        """These records are something else."""
        with self._write() as connection:
            connection.executemany(
                "INSERT OR IGNORE INTO reference_extraction_rejections (entry, address) VALUES (?, ?)",
                [(entry, address) for address in addresses],
            )

    def forget_searches(self, entry: str) -> None:
        """All databases are asked again."""
        with self._write() as connection:
            connection.execute("DELETE FROM reference_extraction_searches WHERE entry = ?", (entry,))

    def accept(self, entry: str, database: str, suggestion: RecordSuggestion) -> str:
        """Give an entry the data of its record. If another entry is the same publication, both become one.

        Args:
            entry: Key of the entry
            database: Name of the database
            suggestion: The record

        Returns:
            The key of the entry that has the data now, or an empty text if this was not possible
        """
        with self._archive.lock:
            entries, content = self._archive.entries([entry])
            item = entries.get(entry)
            change = adapt(suggestion.item, content.schema)
            if item is None or change is None:
                return ""
            twin = self._twin(entry, change, content)
            if twin:
                self._archive.join(entry, twin)
                return twin if self.known([twin])[twin].record else self.accept(twin, database, suggestion)
            if not _replace(content, item, change):
                return ""
            with self._write() as connection:
                # The first data is that of the PDF, also if the user chooses another record later
                connection.execute(
                    """
                    INSERT INTO reference_extraction_records (entry, database, address, page, before)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT (entry) DO UPDATE
                    SET database = excluded.database, address = excluded.address, page = excluded.page
                    """,
                    (entry, database, suggestion.address, suggestion.page, copy_of(item).model_dump_json()),
                )
                connection.execute(
                    "DELETE FROM reference_extraction_rejections WHERE entry = ? AND address = ?",
                    (entry, suggestion.address),
                )
            return entry

    def undo(self, entry: str) -> None:
        """Bring back the data that was extracted from the PDF. The record is not suggested again."""
        with self._archive.lock:
            entries, content = self._archive.entries([entry])
            with self._context.libraries.open(self._archive.library).read() as connection:
                row = connection.execute(
                    "SELECT address, before FROM reference_extraction_records WHERE entry = ?", (entry,)
                ).fetchone()
            if row is None or entry not in entries:
                raise NotFound("This reference has no record any more")
            if not _replace(content, entries[entry], ItemChange.model_validate_json(row["before"])):
                raise NotFound("This reference has changed in the meantime. Please try again")
            with self._write() as connection:
                connection.execute("DELETE FROM reference_extraction_records WHERE entry = ?", (entry,))
            self.reject(entry, [row["address"]])

    def keeper(self) -> "Keeper":
        """For one search of `RecordFinder`."""
        return Keeper(self)

    def _twin(self, entry: str, change: ItemChange, content: LibraryContent) -> str | None:
        """Another entry with an identifier of the record."""
        work = publication_of(as_item(change), content.schema)
        return self._indexes.use(self._archive.library, content, lambda index: index.same(work, but_not=[entry]))

    def _write(self) -> AbstractContextManager[sqlite3.Connection]:
        return self._context.libraries.open(self._archive.library).write()


class Keeper(RecordKeeper):
    """Gives entries the data of their records during a search."""

    def __init__(self, records: Records):
        self._records = records
        self.changed: set[str] = set()
        """Entries that have got the data of a record"""

    def known(self, key: str) -> Mapping[str, list[RecordSuggestion]]:
        return self._records.known([key])[key].found

    def remember(self, key: str, database: RecordDatabase, found: list[RecordSuggestion]) -> None:
        self._records.remember(key, database.id, found)

    def accept(self, key: str, database: RecordDatabase, suggestion: RecordSuggestion) -> bool:
        if suggestion.address in self._records.known([key])[key].rejected:
            return False
        changed = self._records.accept(key, database.label, suggestion)
        if changed:
            self.changed.add(changed)
        return bool(changed)


def suggestions(known: Known, databases: Sequence[RecordDatabase]) -> list[tuple[RecordDatabase, RecordSuggestion]]:
    """The records that a user can choose from, in the order of the databases."""
    return [
        (database, suggestion)
        for database in databases
        for suggestion in known.found.get(database.id, ())
        if suggestion.address not in known.rejected
    ]


def copy_of(item: Item) -> ItemChange:
    """A new item with the same content."""
    return ItemChange.model_validate(
        item.model_dump(include={"type", "fields", "pids", "tags"})
        | {"creators": [creator.model_dump(exclude={"name"}) for creator in item.creators]}
    )


def _replace(content: LibraryContent, item: Item, new: ItemChange) -> bool:
    """Give an item other content. Nothing of the old one stays."""
    change = ItemChange(
        key=item.key,
        version=item.version,
        type=new.type,
        fields=dict.fromkeys(item.fields, "") | new.fields,
        pids={name: [] for name in item.pids} | new.pids,
        creators=new.creators or [],
        tags=new.tags or [],
    )
    [result] = content.save([change])
    return result.status is Status.SAVED
