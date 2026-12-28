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

FOR_RECORDS = (
    # Which databases were asked for an entry, and what they have
    """CREATE TABLE reference_extraction_searches (
        entry TEXT NOT NULL,
        database TEXT NOT NULL,    -- ID
        asked TEXT NOT NULL,
        found TEXT NOT NULL,       -- JSON, a list of RecordSuggestion
        PRIMARY KEY (entry, database)
    ) WITHOUT ROWID""",
    # Entries that have the data of a record
    """CREATE TABLE reference_extraction_records (
        entry TEXT NOT NULL PRIMARY KEY,
        database TEXT NOT NULL,    -- name
        address TEXT NOT NULL,
        page TEXT NOT NULL,
        before TEXT NOT NULL       -- JSON, an ItemChange with the data from the PDF
    ) WITHOUT ROWID""",
    # Records that are something else, as users have decided
    """CREATE TABLE reference_extraction_rejections (
        entry TEXT NOT NULL,
        address TEXT NOT NULL,
        PRIMARY KEY (entry, address)
    ) WITHOUT ROWID""",
)


def create_for_records(connection: sqlite3.Connection) -> None:
    """Create the tables about records in databases."""
    for statement in FOR_RECORDS:
        connection.execute(statement)


def create(connection: sqlite3.Connection) -> None:
    """Create the tables about citations."""
    for statement in STATEMENTS:
        connection.execute(statement)
