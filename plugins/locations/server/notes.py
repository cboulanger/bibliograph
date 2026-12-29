"""Remembers for each field of a copy what it was like, and which changes of the other copies it takes into account.

The time of the last change does not tell which value is newer, because it also changes with tags, folders and relations. Notes
contain checksums and no content, so they reveal nothing about the libraries.
"""

import hashlib
import json
import sqlite3
import time
from collections.abc import Collection, Iterable, Mapping, Sequence
from itertools import batched
from typing import Annotated

from bibliograph.plugin_api import Candidate, ComparedPart, Database, Place
from pydantic import BaseModel, Field, TypeAdapter

from .deciding import Cell, cell_of, cells_of, common_parts, join, same_values

BATCH_SIZE = 500


class FieldNote(BaseModel):
    """What is known about a field of a copy."""

    checksum: str = Field(max_length=64)
    seen: Annotated[dict[str, int], Field(max_length=1000)]
    """How many changes of each copy the value takes into account, by the place of the copy"""
    left: bool = False
    """Somebody wants it to stay different from the other copies. This ends when the value changes"""


class ItemNotes(BaseModel):
    """What is known about a copy."""

    version: int = 0
    """The version of the item in which a value was last seen to change"""
    fields: Annotated[dict[str, FieldNote], Field(max_length=1000)] = {}
    """By their general names"""


_FIELDS = TypeAdapter(dict[str, FieldNote])


def create_table(connection: sqlite3.Connection) -> None:
    """The first version of the table."""
    connection.execute(
        "CREATE TABLE locations_notes (library TEXT NOT NULL, key TEXT NOT NULL, version INTEGER NOT NULL, fields TEXT NOT NULL, PRIMARY KEY (library, key)) WITHOUT ROWID"
    )


def name_of(place: Place) -> str:
    """How a copy is called in `FieldNote.seen`."""
    return f"{place.library}/{place.key}"


def checksum(cell: Cell) -> str:
    """Tells whether a value has changed."""
    content = [[each.role, each.family, each.given, sorted(each.pids)] for each in cell.names]
    return hashlib.sha256(json.dumps(content).encode()).hexdigest()[:32]


class Notes:
    """The notes about all copies."""

    def __init__(self, database: Database):
        self._database = database

    def update(self, groups: Sequence[Sequence[Candidate]]) -> dict[Place, ItemNotes]:
        """Compare copies with the notes, and note what has changed.

        Args:
            groups: Items that are the same. A group needs not contain all of them

        Returns:
            The present notes about these items
        """
        places = {each.place for group in groups for each in group}
        with self._database.read() as connection:
            stored = _read(connection, places)
        if _noticed(groups, stored) == stored:
            return stored
        with self._database.write() as connection:
            stored = _read(connection, places)
            present = _noticed(groups, stored)
            _write(connection, {place: each for place, each in present.items() if stored.get(place) != each})
        return present

    def agree(self, holders: Mapping[str, Collection[Place]], group: Collection[Place]) -> None:
        """Note that somebody has compared copies and decided which value is right.

        Args:
            holders: The copies that have the right value now, by the field
            group: All that were compared
        """
        with self._database.write() as connection:
            stored = _read(connection, group)
            for field, places in holders.items():
                known = {place: notes.fields[field] for place, notes in stored.items() if field in notes.fields}
                right = [known[place] for place in places if place in known]
                if not right:
                    continue
                seen = join(each.seen for each in known.values())
                if any(place not in places and dict(each.seen) == seen for place, each in known.items()):
                    # The user prefers the older value
                    first = name_of(min(places))
                    seen[first] = seen.get(first, 0) + 1
                for each in right:
                    each.seen = seen
            _write(connection, stored)

    def leave(self, field_places: Mapping[str, Collection[Place]], *, left: bool) -> None:
        """Note that copies shall stay different in some fields, or take it back."""
        with self._database.write() as connection:
            stored = _read(connection, {place for places in field_places.values() for place in places})
            for field, places in field_places.items():
                for place in places:
                    if place in stored and field in stored[place].fields:
                        stored[place].fields[field].left = left
            _write(connection, stored)

    def read(self, places: Collection[Place]) -> dict[Place, ItemNotes]:
        """The notes as they are."""
        with self._database.read() as connection:
            return _read(connection, places)

    def write(self, notes: Mapping[Place, ItemNotes]) -> None:
        """Replace notes, to undo a change."""
        with self._database.write() as connection:
            _write(connection, notes)

    def keys(self, library: str) -> list[str]:
        """The items of a library about which there are notes."""
        with self._database.read() as connection:
            rows = connection.execute("SELECT key FROM locations_notes WHERE library = ?", (library,))
            return [row[0] for row in rows]

    def forget(self, library: str, keys: Iterable[str] | None = None) -> None:
        """Delete the notes about items, or about a whole library."""
        with self._database.write() as connection:
            if keys is None:
                connection.execute("DELETE FROM locations_notes WHERE library = ?", (library,))
            else:
                connection.executemany(
                    "DELETE FROM locations_notes WHERE library = ? AND key = ?", [(library, key) for key in keys]
                )


def _read(connection: sqlite3.Connection, places: Iterable[Place]) -> dict[Place, ItemNotes]:
    by_library: dict[str, list[str]] = {}
    for place in places:
        by_library.setdefault(place.library, []).append(place.key)
    found = {}
    for library, keys in by_library.items():
        for batch in batched(keys, BATCH_SIZE, strict=False):
            marks = ", ".join("?" * len(batch))
            sql = f"SELECT key, version, fields FROM locations_notes WHERE library = ? AND key IN ({marks})"
            for key, version, fields in connection.execute(sql, (library, *batch)):
                found[Place(library, key)] = ItemNotes(version=version, fields=_FIELDS.validate_json(fields))
    return found


def _write(connection: sqlite3.Connection, notes: Mapping[Place, ItemNotes]) -> None:
    connection.executemany(
        "INSERT OR REPLACE INTO locations_notes (library, key, version, fields) VALUES (?, ?, ?, ?)",
        [
            (place.library, place.key, each.version, _FIELDS.dump_json(each.fields).decode())
            for place, each in notes.items()
        ],
    )


def _noticed(groups: Sequence[Sequence[Candidate]], stored: Mapping[Place, ItemNotes]) -> dict[Place, ItemNotes]:
    """The notes after a look at the present values."""
    present = {place: each.model_copy(deep=True) for place, each in stored.items()}
    for group in groups:
        parts = {part.name: part for part in common_parts(group)}
        # A value can have disappeared from all copies
        noted = {name for each in group if each.place in present for name in present[each.place].fields}
        for name in [*parts, *sorted(noted - parts.keys())]:
            part = parts.get(name) or ComparedPart(name)
            known: dict[int, FieldNote] = {}
            for number, candidate in enumerate(group):
                cell = cell_of(part, candidate)
                if cell is not None:
                    note = _notice(name, checksum(cell), candidate, present.setdefault(candidate.place, ItemNotes()))
                    if note:
                        known[number] = note
            for numbers in same_values(cells_of(part, group)):
                same = [known[number] for number in numbers if number in known]
                seen = join(each.seen for each in same)
                for each in same:
                    each.seen = seen
    return present


def _notice(field: str, present: str, candidate: Candidate, notes: ItemNotes) -> FieldNote | None:
    """The note about a value, or None if a later state of the item was noted already."""
    place, item, _ = candidate
    known = notes.fields.get(field)
    if known is not None and known.checksum == present:
        return known
    if item.version < notes.version:
        return None
    own = name_of(place)
    if known is None:
        # A number that no other copy can have noted yet, also after the notes were deleted. So nobody seems to know this value
        seen = {own: time.time_ns() // 1_000_000}
    else:
        seen = known.seen | {own: known.seen.get(own, 0) + 1}
    notes.fields[field] = FieldNote(checksum=present, seen=seen)
    notes.version = item.version
    return notes.fields[field]
