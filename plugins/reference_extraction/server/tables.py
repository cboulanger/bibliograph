"""Tables in the file of the library "Cited references". The files of all other libraries have them too, but empty."""

import sqlite3

STATEMENTS = (
    # Who cites what. The entry is an item of this library
    """CREATE TABLE reference_extraction_citations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        library TEXT NOT NULL,
        item TEXT NOT NULL,
        entry TEXT NOT NULL,
        text TEXT NOT NULL,
        places TEXT NOT NULL,      -- JSON
        service TEXT NOT NULL,
        attachment TEXT NOT NULL,  -- empty if the PDF was not from the library
        found TEXT NOT NULL,
        UNIQUE (library, item, entry)
    )""",
    "CREATE INDEX reference_extraction_citations_entry ON reference_extraction_citations (entry)",
    # What users have decided, or what has become of an entry in a library
    """CREATE TABLE reference_extraction_matches (
        entry TEXT NOT NULL,
        library TEXT NOT NULL,
        key TEXT NOT NULL,
        is_same INTEGER NOT NULL,
        PRIMARY KEY (entry, library, key)
    ) WITHOUT ROWID""",
    "CREATE INDEX reference_extraction_matches_key ON reference_extraction_matches (library, key)",
)


def create(connection: sqlite3.Connection) -> None:
    """Create all tables."""
    for statement in STATEMENTS:
        connection.execute(statement)
