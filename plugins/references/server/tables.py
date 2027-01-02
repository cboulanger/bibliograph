"""Tables of the plugin in the file of each library."""

import sqlite3

STATEMENTS = (
    # `version` counts the changes in this file. `remote_version` is the last known version in the other system, if any
    "CREATE TABLE references_state (version INTEGER NOT NULL, remote_version INTEGER NOT NULL)",
    "INSERT INTO references_state VALUES (0, 0)",
    """CREATE TABLE references_folders (
        key TEXT PRIMARY KEY,
        version INTEGER NOT NULL,
        remote_version INTEGER NOT NULL,
        name TEXT NOT NULL,
        parent TEXT REFERENCES references_folders ON DELETE CASCADE
    )""",
    "CREATE INDEX references_folders_parent ON references_folders (parent)",
    "CREATE INDEX references_folders_version ON references_folders (version)",
    # `title`, `year` and `publication` repeat fields for the table; those with `_sort` are for sorting
    """CREATE TABLE references_items (
        key TEXT PRIMARY KEY,
        version INTEGER NOT NULL,
        remote_version INTEGER NOT NULL,
        type TEXT NOT NULL,
        parent TEXT REFERENCES references_items ON DELETE CASCADE,
        fields TEXT NOT NULL,  -- JSON
        tags TEXT NOT NULL,    -- JSON
        created TEXT NOT NULL,
        modified TEXT NOT NULL,
        title TEXT NOT NULL,
        title_sort TEXT NOT NULL,
        year TEXT NOT NULL,
        publication TEXT NOT NULL,
        publication_sort TEXT NOT NULL,
        publication_field TEXT  -- where the type keeps the title of the journal, book etc.
    )""",
    "CREATE INDEX references_items_parent ON references_items (parent, title_sort)",
    "CREATE INDEX references_items_version ON references_items (version)",
    """CREATE TABLE references_creators (
        item TEXT NOT NULL REFERENCES references_items ON DELETE CASCADE,
        position INTEGER NOT NULL,
        role TEXT NOT NULL,
        family TEXT NOT NULL,
        given TEXT,  -- NULL: the name has only one part
        pid TEXT,
        sort TEXT NOT NULL,
        PRIMARY KEY (item, position)
    ) WITHOUT ROWID""",
    "CREATE INDEX references_creators_pid ON references_creators (pid) WHERE pid IS NOT NULL",
    # Identifiers of fields that contain a name
    """CREATE TABLE references_pids (
        item TEXT NOT NULL REFERENCES references_items ON DELETE CASCADE,
        field TEXT NOT NULL,
        pid TEXT NOT NULL,
        PRIMARY KEY (item, field)
    ) WITHOUT ROWID""",
    "CREATE INDEX references_pids_pid ON references_pids (pid)",
    """CREATE TABLE references_folder_items (
        folder TEXT NOT NULL REFERENCES references_folders ON DELETE CASCADE,
        item TEXT NOT NULL REFERENCES references_items ON DELETE CASCADE,
        PRIMARY KEY (folder, item)
    ) WITHOUT ROWID""",
    "CREATE INDEX references_folder_items_item ON references_folder_items (item)",
    """CREATE TABLE references_entities (
        pid TEXT PRIMARY KEY,
        kind TEXT NOT NULL,
        name TEXT NOT NULL,
        sort TEXT NOT NULL,
        note TEXT NOT NULL
    )""",
    """CREATE TABLE references_deleted (
        kind TEXT NOT NULL,  -- 'item' or 'folder'
        key TEXT NOT NULL,
        version INTEGER NOT NULL,
        PRIMARY KEY (kind, key)
    ) WITHOUT ROWID""",
)


SEARCH_STATEMENTS = (
    "ALTER TABLE references_items ADD COLUMN trashed INTEGER NOT NULL DEFAULT 0",
    # One row for each text of an item. The index has the same numbers, but does not contain the text again
    """CREATE TABLE references_texts (
        id INTEGER PRIMARY KEY,
        item TEXT NOT NULL REFERENCES references_items ON DELETE CASCADE,
        place TEXT NOT NULL  -- as in `Words.places`
    )""",
    "CREATE INDEX references_texts_item ON references_texts (item)",
    "CREATE VIRTUAL TABLE references_search USING fts5 (text, content='', contentless_delete=1, tokenize='unicode61', prefix='2 3')",
)


# Names from authority files, so that sorting and searching need only this file. They are 0 in `own`
NAMES_STATEMENT = "ALTER TABLE references_entities ADD COLUMN own INTEGER NOT NULL DEFAULT 1"


LINKS_STATEMENTS = (
    # The identifiers of names, in their order. A place is the field, or `:` and the position of the creator
    """CREATE TABLE references_links (
        item TEXT NOT NULL REFERENCES references_items ON DELETE CASCADE,
        place TEXT NOT NULL,
        number INTEGER NOT NULL,
        pid TEXT NOT NULL,
        PRIMARY KEY (item, place, number)
    ) WITHOUT ROWID""",
    "CREATE INDEX references_links_pid ON references_links (pid)",
    "INSERT INTO references_links SELECT item, ':' || position, 0, pid FROM references_creators WHERE pid IS NOT NULL",
    "INSERT INTO references_links SELECT item, field, 0, pid FROM references_pids",
    "DROP TABLE references_pids",
    "DROP INDEX references_creators_pid",
    "ALTER TABLE references_creators DROP COLUMN pid",
)


FILES_STATEMENTS = (
    # The files of attachments are in a storage. This is what is known about them, in libraries of our own
    """CREATE TABLE references_files (
        item TEXT PRIMARY KEY REFERENCES references_items ON DELETE CASCADE,
        name TEXT NOT NULL,
        media_type TEXT NOT NULL,
        md5 TEXT NOT NULL,
        mtime INTEGER NOT NULL  -- milliseconds
    ) WITHOUT ROWID""",
)

PEOPLE_STATEMENTS = (
    # Who has created an item, and the latest change of everybody who has changed it
    """CREATE TABLE references_people (
        item TEXT NOT NULL REFERENCES references_items ON DELETE CASCADE,
        action TEXT NOT NULL,  -- 'created' or 'modified'
        person TEXT NOT NULL,  -- as in `Contribution`
        time TEXT NOT NULL,    -- empty: not known
        PRIMARY KEY (item, action, person)
    ) WITHOUT ROWID""",
    "CREATE UNIQUE INDEX references_people_creator ON references_people (item) WHERE action = 'created'",
)

# For people whom only another system knows
NAMED_PEOPLE_STATEMENTS = (
    "ALTER TABLE references_people ADD COLUMN name TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE references_people ADD COLUMN address TEXT NOT NULL DEFAULT ''",
)

RELATIONS_STATEMENTS = (
    """CREATE TABLE references_statements (
        item TEXT NOT NULL REFERENCES references_items ON DELETE CASCADE,
        number INTEGER NOT NULL,
        id TEXT NOT NULL,       -- empty if there are no qualifiers
        subject TEXT NOT NULL,  -- empty: the item itself
        predicate TEXT NOT NULL,
        kind TEXT NOT NULL,     -- 'item', 'iri' or 'text'
        object TEXT NOT NULL,
        datatype TEXT NOT NULL,
        language TEXT NOT NULL,
        PRIMARY KEY (item, number),
        UNIQUE (item, subject, predicate, kind, object, datatype, language, id)
    ) WITHOUT ROWID""",
    "CREATE INDEX references_statements_object ON references_statements (object, predicate)",
    "CREATE INDEX references_statements_predicate ON references_statements (predicate)",
    # What is said about a statement, such as the time in which it is true
    """CREATE TABLE references_qualifiers (
        item TEXT NOT NULL,
        number INTEGER NOT NULL,
        position INTEGER NOT NULL,
        predicate TEXT NOT NULL,
        kind TEXT NOT NULL,
        object TEXT NOT NULL,
        datatype TEXT NOT NULL,
        language TEXT NOT NULL,
        PRIMARY KEY (item, number, position),
        FOREIGN KEY (item, number) REFERENCES references_statements ON DELETE CASCADE
    ) WITHOUT ROWID""",
)


def create(connection: sqlite3.Connection) -> None:
    """Create all tables."""
    for statement in STATEMENTS:
        connection.execute(statement)


def add_search(connection: sqlite3.Connection) -> None:
    """Create the trash and the search index. The index is still empty."""
    for statement in SEARCH_STATEMENTS:
        connection.execute(statement)


def add_names(connection: sqlite3.Connection) -> None:
    """Distinguish names that the library has given from those of authority files."""
    connection.execute(NAMES_STATEMENT)


def add_links(connection: sqlite3.Connection) -> None:
    """Let names have several identifiers."""
    for statement in LINKS_STATEMENTS:
        connection.execute(statement)


def add_files(connection: sqlite3.Connection) -> None:
    """Let attachments have files."""
    for statement in FILES_STATEMENTS:
        connection.execute(statement)


def add_people(connection: sqlite3.Connection) -> None:
    """Let items know who has created and changed them."""
    for statement in PEOPLE_STATEMENTS:
        connection.execute(statement)


def add_named_people(connection: sqlite3.Connection) -> None:
    """Let people of other systems have a name."""
    for statement in NAMED_PEOPLE_STATEMENTS:
        connection.execute(statement)


def add_statements(connection: sqlite3.Connection) -> None:
    """Let items have statements."""
    for statement in RELATIONS_STATEMENTS:
        connection.execute(statement)
