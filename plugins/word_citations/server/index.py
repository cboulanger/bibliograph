"""An index of all libraries in Zotero, made for suggestions while somebody types."""

import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from itertools import batched
from pathlib import Path
from threading import Lock

from bibliograph.plugin_api import (
    NO_PUBLICATIONS,
    CslItem,
    Database,
    Item,
    LibraryContent,
    Schema,
    describe,
    sort_text,
    sql,
    to_csl,
    words_of,
)

BATCH_SIZE = 500
MIN_PART = 3
"""Letters. The index finds parts of words from this length. Shorter ones have to be the beginning of a word"""
MAX_WORDS = 12
MAX_USES = 500
"""How many citations of each user are remembered"""
FILLERS = frozenset({"et", "al", "and", "und"})
"""What stands between names in a citation"""

TABLES = """
    CREATE TABLE libraries (id TEXT PRIMARY KEY, version INTEGER NOT NULL);
    CREATE TABLE entries (
        id INTEGER PRIMARY KEY,
        library TEXT NOT NULL,
        key TEXT NOT NULL,
        persons TEXT NOT NULL,
        year TEXT NOT NULL,
        title TEXT NOT NULL,
        publication TEXT NOT NULL,
        csl TEXT NOT NULL,
        UNIQUE (library, key)
    );
    CREATE VIRTUAL TABLE words USING fts5(text, content='', contentless_delete=1, tokenize='trigram');
    CREATE TABLE uses (
        user TEXT NOT NULL,
        library TEXT NOT NULL,
        key TEXT NOT NULL,
        number INTEGER NOT NULL,
        PRIMARY KEY (user, library, key)
    )
"""


@dataclass(frozen=True)
class Suggestion:
    """An item that fits what was typed."""

    library: str
    key: str
    csl: CslItem


class SuggestionIndex:
    """One file with the persons, years, titles and publications of many libraries.

    Everything except the citations of the users can be read again from the libraries at any time.
    """

    def __init__(self, path: Path):
        self._database = Database(path, lambda: [sql("word_citations", 1, TABLES)])
        self._updating = Lock()

    def close(self) -> None:
        """Close the file."""
        self._database.close()

    def known(self) -> set[str]:
        """The libraries that were read completely at least once."""
        with self._database.read() as connection:
            return {row["id"] for row in connection.execute("SELECT id FROM libraries")}

    def update(self, library: str, content: LibraryContent) -> None:
        """Read what has changed in a library."""
        with self._updating:
            with self._database.read() as connection:
                row = connection.execute("SELECT version FROM libraries WHERE id = ?", (library,)).fetchone()
            changes = content.changes(row["version"] if row else 0)
            self._remove(library, changes.deleted_items)
            for keys in batched(changes.items, BATCH_SIZE, strict=False):
                self._put(library, keys, content.get(keys), content.schema)
            with self._database.write() as connection:
                connection.execute("INSERT OR REPLACE INTO libraries VALUES (?, ?)", (library, changes.version))

    def forget(self, library: str) -> None:
        """Remove a library."""
        with self._updating, self._database.write() as connection:
            connection.execute(
                "DELETE FROM words WHERE rowid IN (SELECT id FROM entries WHERE library = ?)", (library,)
            )
            connection.execute("DELETE FROM entries WHERE library = ?", (library,))
            connection.execute("DELETE FROM libraries WHERE id = ?", (library,))

    def note_use(self, user: str, library: str, key: str) -> None:
        """Remember that a user has cited an item, which then comes earlier in the suggestions."""
        with self._database.write() as connection:
            last = connection.execute("SELECT max(number) FROM uses WHERE user = ?", (user,)).fetchone()[0] or 0
            connection.execute("INSERT OR REPLACE INTO uses VALUES (?, ?, ?, ?)", (user, library, key, last + 1))
            connection.execute("DELETE FROM uses WHERE user = ? AND number <= ?", (user, last + 1 - MAX_USES))

    def forget_user(self, user: str) -> None:
        """Remove the citations of a user."""
        with self._database.write() as connection:
            connection.execute("DELETE FROM uses WHERE user = ?", (user,))

    def find(self, text: str, libraries: Collection[str], user: str, limit: int) -> list[Suggestion]:
        """The items that contain all words, the best first.

        A word counts most in the names, then as the year, in the title, and in the publication, and more at the beginning
        of a word. Among equals, those come first that the user has cited last, then newer ones. A publication that is in
        several libraries is returned once.

        Args:
            text: What was typed
            libraries: Where to look. The caller has checked the rights
            user: ID of the user
            limit: How many items to return
        """
        words = list(dict.fromkeys(words_of(sort_text(text))))
        words = ([word for word in words if word not in FILLERS] or words)[:MAX_WORDS]
        if not words or not libraries:
            return []
        names = {f"w{number}": word for number, word in enumerate(words)}
        score = " + ".join(_SCORE.format(name=name) for name in names)
        conditions = [f"entries.library IN ({', '.join(f':l{number}' for number in range(len(libraries)))})"]
        long = [word for word in words if len(word) >= MIN_PART]
        if long:
            conditions.append("entries.id IN (SELECT rowid FROM words WHERE words MATCH :match)")
        conditions += [_BEGINS.format(name=name) for name, word in names.items() if len(word) < MIN_PART]
        with self._database.read() as connection:
            rows = connection.execute(
                f"""
                SELECT entries.id, entries.library, entries.key, persons, year, title, {score} AS score
                FROM entries LEFT JOIN uses
                    ON uses.user = :user AND uses.library = entries.library AND uses.key = entries.key
                WHERE {" AND ".join(conditions)}
                ORDER BY score DESC, uses.number DESC, year DESC, title, entries.id
                """,
                {
                    **names,
                    **{f"l{number}": library for number, library in enumerate(libraries)},
                    # The words contain only letters and digits
                    "match": " AND ".join(f'"{word}"' for word in long),
                    "user": user,
                },
            )
            found: dict[tuple[str, str, str], tuple[int, str, str]] = {}
            for row in rows:
                found.setdefault((row["persons"], row["year"], row["title"]), (row["id"], row["library"], row["key"]))
                if len(found) == limit:
                    break
            return [
                Suggestion(
                    library,
                    key,
                    json.loads(connection.execute("SELECT csl FROM entries WHERE id = ?", (number,)).fetchone()["csl"]),
                )
                for number, library, key in found.values()
            ]

    def _put(self, library: str, keys: Sequence[str], items: Sequence[Item], schema: Schema) -> None:
        self._remove(library, keys)
        with self._database.write() as connection:
            for item in items:
                if item.parent or item.trashed or item.type in NO_PUBLICATIONS:
                    continue
                _, year, title = describe(item, schema)
                publication = item.fields.get(schema.field_for(item.type, "publicationTitle") or "", "")
                persons = " ".join(f"{creator.family} {creator.given or ''}" for creator in item.creators)
                texts = [" ".join(words_of(sort_text(text))) for text in (persons, year, title, publication)]
                csl = {name: value for name, value in to_csl(item, schema, item.key).items() if name != "abstract"}
                row = connection.execute(
                    "INSERT INTO entries (library, key, persons, year, title, publication, csl) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (library, item.key, *texts, json.dumps(csl, ensure_ascii=False)),
                )
                connection.execute("INSERT INTO words (rowid, text) VALUES (?, ?)", (row.lastrowid, "\n".join(texts)))

    def _remove(self, library: str, keys: Sequence[str]) -> None:
        with self._database.write() as connection:
            for key in keys:
                row = connection.execute(
                    "DELETE FROM entries WHERE library = ? AND key = ? RETURNING id", (library, key)
                ).fetchone()
                if row:
                    connection.execute("DELETE FROM words WHERE rowid = ?", (row["id"],))


# The texts consist of words with one space between them
_SCORE = """CASE
    WHEN instr(' ' || persons, ' ' || :{name}) THEN 12
    WHEN instr(persons, :{name}) THEN 8
    WHEN year = :{name} THEN 6
    WHEN instr(' ' || title, ' ' || :{name}) THEN 3
    WHEN instr(title, :{name}) THEN 2
    ELSE 1 END"""
_BEGINS = "instr(' ' || persons || ' ' || year || ' ' || title || ' ' || publication, ' ' || :{name})"
