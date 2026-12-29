"""All items of a library whose copies differ.

The relations of all items are kept in `app.db`, because only the items themselves tell about them, and reading a large library takes
seconds. After that, only what has changed is read. Libraries in Zotero without a copy cannot be read like this, and are left out.
"""

import sqlite3
import threading
from collections.abc import Collection, Iterable, Sequence
from itertools import batched

from bibliograph.plugin_api import (
    NO_PUBLICATIONS,
    SAME_AS,
    BibliographError,
    Candidate,
    Database,
    LibraryContent,
    Place,
    UserLibraries,
    related,
)

from .finding import MAX_ITEMS
from .notes import Notes
from .updating import Comparison, comparison_of

BATCH_SIZE = 500
COMPARED_AT_ONCE = 100

Copies = tuple[Place, ...]
"""Items that are the same, in the order of their places"""


def create_tables(connection: sqlite3.Connection) -> None:
    """The first version of the tables."""
    connection.execute(
        "CREATE TABLE locations_links (library TEXT NOT NULL, key TEXT NOT NULL, other_library TEXT NOT NULL, other_key TEXT NOT NULL, PRIMARY KEY (library, key, other_library, other_key)) WITHOUT ROWID"
    )
    connection.execute("CREATE TABLE locations_read (library TEXT PRIMARY KEY, version INTEGER NOT NULL) WITHOUT ROWID")


class Overview:
    """Knows which items are the same, and remembers whether they differ."""

    def __init__(self, database: Database, notes: Notes):
        self._database = database
        self._notes = notes
        self._lock = threading.Lock()
        self._groups: dict[frozenset[str], list[Copies]] = {}
        """All copies in some libraries. Forgotten when a relation changes"""
        self._different: dict[Copies, bool] = {}
        self._concerned: dict[Place, set[Copies]] = {}
        """The groups in `_different` that contain an item"""

    def find(self, libraries: UserLibraries, library: str) -> list[Copies]:
        """The items of a library that have copies in the libraries of the user, together with these."""
        with self._lock:
            readable = frozenset(each for each in libraries if self._follow(libraries, each))
            if readable not in self._groups:
                self._groups[readable] = self._read_groups(readable)
            return [group for group in self._groups[readable] if any(place.library == library for place in group)]

    def different(self, libraries: UserLibraries, library: str) -> set[str]:
        """The keys of the items in a library whose copies differ."""
        groups = self.find(libraries, library)
        with self._lock:
            unknown = [each for each in groups if each not in self._different]
        for batch in batched(unknown, COMPARED_AT_ONCE, strict=False):
            compared = self.compare(libraries, batch)
            with self._lock:
                for group in batch:
                    comparison = compared.get(group)
                    self._different[group] = bool(comparison and comparison.decisions)
                    for place in group:
                        self._concerned.setdefault(place, set()).add(group)
        with self._lock:
            return {
                place.key
                for group in groups
                if self._different.get(group)
                for place in group
                if place.library == library
            }

    def compare(self, libraries: UserLibraries, groups: Sequence[Copies]) -> dict[Copies, Comparison]:
        """Compare copies. Groups of which not enough items are left are missing in the result."""
        found = read_candidates(libraries, [place for group in groups for place in group])
        candidates = {
            group: present
            for group in groups
            if len(present := [found[place] for place in group if place in found]) > 1
        }
        notes = self._notes.update(list(candidates.values()))
        return {group: comparison_of(present, notes) for group, present in candidates.items()}

    def forget_places(self, places: Iterable[Place]) -> None:
        """Compare these items again, because somebody has decided whether they shall differ."""
        with self._lock:
            self._forget(places)

    def forget(self, library: str) -> None:
        """Read a library again, because items can have disappeared from it without a trace."""
        with self._lock, self._database.write() as connection:
            connection.execute("DELETE FROM locations_links WHERE library = ?", (library,))
            connection.execute("DELETE FROM locations_read WHERE library = ?", (library,))
            self._groups.clear()
            self._different.clear()
            self._concerned.clear()

    def _forget(self, places: Iterable[Place]) -> None:
        for place in places:
            for group in self._concerned.pop(place, ()):
                self._different.pop(group, None)

    def _follow(self, libraries: UserLibraries, library: str) -> bool:
        """Read what has changed in a library, and return whether that is possible."""
        try:
            content = libraries.open(library)
            if not content.can_read_all() or not content.schema.statements:
                return False
            with self._database.read() as connection:
                row = connection.execute("SELECT version FROM locations_read WHERE library = ?", (library,)).fetchone()
            version = row[0] if row else 0
            changes = content.changes(version)
            changed = [*changes.items, *changes.deleted_items]
            links = _links(library, content, changes.items)
        except BibliographError:
            return False  # It does not answer
        if row and changes.version == version and not changed:
            return True
        with self._database.write() as connection:
            before = _stored(connection, library, changed)
            if before != links:
                connection.executemany(
                    "DELETE FROM locations_links WHERE library = ? AND key = ?", [(library, key) for key in changed]
                )
                connection.executemany("INSERT INTO locations_links VALUES (?, ?, ?, ?)", sorted(links))
                self._groups.clear()
            connection.execute("INSERT OR REPLACE INTO locations_read VALUES (?, ?)", (library, changes.version))
        self._forget(Place(library, key) for key in changed)
        return True

    def _read_groups(self, readable: Collection[str]) -> list[Copies]:
        """Follow the relations between items in these libraries, also through others and in both directions."""
        parents: dict[Place, Place] = {}

        def root(place: Place) -> Place:
            while (parent := parents.setdefault(place, place)) != place:
                parents[place] = parents[parent]
                place = parents[place]
            return place

        with self._database.read() as connection:
            for library, key, other_library, other_key in connection.execute("SELECT * FROM locations_links"):
                if library in readable and other_library in readable:
                    parents[root(Place(library, key))] = root(Place(other_library, other_key))
        members: dict[Place, list[Place]] = {}
        for place in list(parents):
            members.setdefault(root(place), []).append(place)
        # One wrong relation can connect very many items
        return [tuple(sorted(each)[:MAX_ITEMS]) for each in members.values() if len(each) > 1]


def _links(library: str, content: LibraryContent, keys: Sequence[str]) -> set[tuple[str, str, str, str]]:
    return {
        (library, item.key, other.library, other.key)
        for batch in batched(keys, BATCH_SIZE, strict=False)
        for item in content.get(batch)
        if not item.trashed
        for other in related(item.statements, library, SAME_AS)
    }


def _stored(connection: sqlite3.Connection, library: str, keys: Sequence[str]) -> set[tuple[str, str, str, str]]:
    found: set[tuple[str, str, str, str]] = set()
    for batch in batched(keys, BATCH_SIZE, strict=False):
        marks = ", ".join("?" * len(batch))
        sql = f"SELECT * FROM locations_links WHERE library = ? AND key IN ({marks})"
        found |= {(row[0], row[1], row[2], row[3]) for row in connection.execute(sql, (library, *batch))}
    return found


def read_candidates(libraries: UserLibraries, places: Iterable[Place]) -> dict[Place, Candidate]:
    """The items at these places, except those in the trash. Libraries that do not answer are left out."""
    by_library: dict[str, list[str]] = {}
    for place in places:
        by_library.setdefault(place.library, []).append(place.key)
    found = {}
    for library, keys in by_library.items():
        try:
            content = libraries.open(library)
            items = content.get(keys)
        except BibliographError:
            libraries.give_up(library)
            continue
        for item in items:
            if not item.trashed and not item.parent and item.type not in NO_PUBLICATIONS:
                place = Place(library, item.key)
                found[place] = Candidate(place, item, content.schema)
    return found
