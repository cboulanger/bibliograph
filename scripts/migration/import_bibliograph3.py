"""Imports a database of Bibliograph 3 into a library of Bibliograph 4.

    uv run python scripts/migration/import_bibliograph3.py dump.sql baer data/libraries/ls-baer.db

The source is a dump by `mysqldump` that contains the tables `<prefix>_data_Folder`, `<prefix>_data_Reference` and
`<prefix>_join_Folder_Reference`. The library has to exist already. It can be in use, but users have to reload the page.

Everything is written in one transaction, after a copy of the library was made beside it. Keys follow from the prefix and
the IDs in the source, so a second run adds only what is missing, and changes nothing that is there already.

How the data is mapped, and why: docs/history/2026-12/2026-12-29-import-bibliograph3.md
"""

import argparse
import hashlib
import html
import importlib
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "server") not in sys.path:
    sys.path.insert(0, str(ROOT / "server"))

from bibliograph.library_api import (
    KEY_LETTERS,
    Creator,
    Folder,
    ItemContent,
    ItemQuery,
    Schema,
    new_key,
    note_from_text,
    note_text,
)

SCHEMA_VERSION = 6
"""Version of the tables of the plugin `references` that this script knows"""

Row = Mapping[str, str | None]

ITEM_TYPES = {
    "article": "journalArticle",
    "book": "book",
    "booklet": "book",
    "collection": "book",
    "conference": "conferencePaper",
    "inbook": "bookSection",
    "incollection": "bookSection",
    "inproceedings": "conferencePaper",
    # An issue of a journal. No type fits, but only articles have journal, volume and issue
    "journal": "journalArticle",
    "manual": "report",
    "mastersthesis": "thesis",
    "misc": "document",
    "phdthesis": "thesis",
    "proceedings": "book",
    "techreport": "report",
    "unpublished": "manuscript",
}
TYPING_ERRORS = {"incolletion": "incollection", "inboook": "inbook"}
EXPORTED_AS = {"article", "book", "incollection", "inproceedings", "misc", "phdthesis", "techreport", "unpublished"}
"""Types that the export to BibTeX writes anyway. The others are kept in `extra`, where it finds them"""
EDITED = {"collection", "proceedings"}
"""Bibliograph 2 stored the editors of these types as authors"""

FIELDS: Sequence[tuple[str, tuple[str, ...]]] = (
    ("citekey", ("citationKey",)),
    ("abstract", ("abstractNote",)),
    ("address", ("place",)),
    ("booktitle", ("publicationTitle",)),
    ("journal", ("publicationTitle",)),
    ("publisher", ("publisher",)),
    ("school", ("publisher",)),
    ("institution", ("publisher",)),
    ("organization", ("publisher",)),
    ("series", ("series", "seriesTitle")),
    ("edition", ("edition",)),
    ("volume", ("volume",)),
    ("number", ("issue", "number", "seriesNumber")),
    ("isbn", ("ISBN",)),
    ("issn", ("ISSN",)),
    ("doi", ("DOI",)),
    ("url", ("url",)),
    ("language", ("language",)),
    ("type", ("type",)),
    ("_owner", ("archive",)),
    ("affiliation", ("archive",)),
    ("location", ("archiveLocation",)),
    ("howpublished", ()),
    ("copyright", ()),
    ("price", ()),
    ("_inventory", ()),
    ("crossref", ()),
    ("_source", ()),
    ("_sponsor", ()),
    ("_date_ordered", ()),
    ("_date_received", ()),
    ("_date_reimbursement_requested", ()),
)
"""Our fields by the columns of the source. The first one that the type has and that is empty is used, or else `extra`"""

CONTENT = (
    *("title", "subtitle", "author", "editor", "translator", "booktitle", "journal", "abstract", "contents", "annote"),
    *("note", "publisher", "address", "series", "isbn", "issn", "doi", "url", "pages", "number", "volume"),
    *("institution", "school", "organization", "howpublished"),
)
"""A record without any of these is empty"""

MONTHS = {
    **{name: number for number, name in enumerate(("jan", "feb", "mar", "apr", "may", "jun"), 1)},
    **{name: number for number, name in enumerate(("jul", "aug", "sep", "oct", "nov", "dec"), 7)},
    "mär": 3,
    "mai": 5,
    "okt": 10,
    "dez": 12,
}
MONTH_NAMES = frozenset(
    [
        "january",
        "february",
        "march",
        "april",
        "may",
        "june",
        "july",
        "august",
        "september",
        "october",
        "november",
        "december",
        "januar",
        "februar",
        "märz",
        "mai",
        "juni",
        "juli",
        "oktober",
        "dezember",
    ]
)

_EDITOR = re.compile(r"\((?:hg|hrsg|ed|eds|editor|editors)[.,]*\)", re.IGNORECASE)
_OTHERS = re.compile(r"[\s,]*(?:\bu\. ?a\b\.?|\bet al\b\.?|\.\.\.)\s*$", re.IGNORECASE)
_ORGANIZATION = re.compile(
    r"\b(?:für|for|of|und|and|the|zur|zum|\w*(?:institut|stiftung|ministerium|verband)\w*)\b", re.IGNORECASE
)
_GERMAN_DATE = re.compile(r"(\d{1,2})\. ?(\d{1,2})\. ?(\d{4})")
_CONDITION = re.compile(
    r"\b(category|kategorie|location|standort|author)\s*(=|\bis\b|\bist\b|\benthält\b|\bbeginnt mit\b)"
    r"""\s*("[^"]*"|'[^']*'|[^\s"']+)""",
    re.IGNORECASE,
)
_ALTERNATIVE = re.compile(r'\bOR\s+"([^"]*)"')
SEARCH_FIELDS = {
    "category": "tag",
    "kategorie": "tag",
    "author": "author",
    "location": "archiveLocation",
    "standort": "archiveLocation",
}


class ImportFailed(Exception):
    """The import is not possible. Nothing was written."""


# The dump

_ESCAPES = {"0": "\0", "n": "\n", "r": "\r", "t": "\t", "b": "\b", "Z": "\x1a"}


def read_table(dump: Path, table: str) -> list[Row]:
    """All rows of a table in a dump by `mysqldump`.

    Raises:
        ImportFailed: If the dump does not contain the table
    """
    columns: list[str] = []
    rows: list[Row] = []
    in_definition = found = False
    with dump.open(encoding="utf-8", newline="\n") as lines:
        for line in lines:
            if line.startswith(f"CREATE TABLE `{table}` "):
                in_definition = found = True
            elif in_definition and line.startswith("  `"):
                columns.append(line.split("`")[1])
            elif in_definition and line.startswith(")"):
                in_definition = False
            elif line.startswith(start := f"INSERT INTO `{table}` VALUES "):
                rows += [dict(zip(columns, values, strict=True)) for values in _read_rows(line, len(start))]
    if not found:
        raise ImportFailed(f"The dump does not contain the table '{table}'")
    return rows


def _read_rows(line: str, position: int) -> Iterator[list[str | None]]:
    row: list[str | None] = []
    while line[position] != ";":
        character = line[position]
        if character == "(":
            row = []
        elif character == ")":
            yield row
        elif character == "'":
            text, position = _read_string(line, position + 1)
            row.append(text)
            continue
        elif character != ",":
            end = position
            while line[end] not in ",)":
                end += 1
            word = line[position:end]
            row.append(None if word == "NULL" else word)
            position = end
            continue
        position += 1


def _read_string(line: str, position: int) -> tuple[str, int]:
    parts = []
    while True:
        character = line[position]
        if character == "\\":
            parts.append(_ESCAPES.get(line[position + 1], line[position + 1]))
            position += 2
        elif character != "'":
            parts.append(character)
            position += 1
        elif line[position + 1] == "'":
            parts.append("'")
            position += 2
        else:
            return "".join(parts), position + 1


# Names


@dataclass(frozen=True)
class Names:
    """The names in a field."""

    names: list[tuple[str, str | None]]
    are_editors: bool = False
    is_changed: bool = False
    """Whether something was left out, such as "u.a." """


def read_names(text: str) -> Names:
    """Names as users have entered them: usually `Family, Given; Family, Given`, but also with other separators."""
    text = text.replace("\\n", "\n").replace("\\", "\n")
    are_editors = bool(_EDITOR.search(text))
    without = _EDITOR.sub("", text)
    is_changed = without != text
    names: list[tuple[str, str | None]] = []
    for part in re.split(r"[;\n]", without):
        for name in _split_persons(part):
            short = _OTHERS.sub("", name).strip(" /")
            # Catalogues add places and numbers of conferences: `(100, 1993, Dresden)`
            if short.startswith("(") and short.endswith(")"):
                short = ""
            is_changed |= short != name.strip(" /")
            if short:
                names.append(_read_name(short))
    return Names(names, are_editors, is_changed)


def _split_persons(text: str) -> list[str]:
    """Split at `/` and `and` only if there is a person on each side, because both occur in names of organisations."""
    for separator in ("/", " and "):
        parts = text.strip(" /").split(separator)
        if len(parts) > 1 and all(_read_name(part.strip())[1] for part in parts):
            return parts
    return [text]


def _read_name(text: str) -> tuple[str, str | None]:
    """Family and given name, or only the whole name if it does not look like that of a person."""
    family, comma, given = (part.strip() for part in text.partition(","))
    is_person = family and given and "," not in given and not _ORGANIZATION.search(text)
    if comma and is_person and max(len(family.split()), len(given.split())) <= 4:
        return family, given
    return text.strip(" ,"), None


# Items


@dataclass
class NewItem:
    """An item and the notes that belong to it."""

    key: str
    content: ItemContent
    created: str
    modified: str
    notes: list[str] = field(default_factory=list)
    """HTML"""


def make_key(*parts: str) -> str:
    """A key that is always the same for the same object of the source."""
    number = int.from_bytes(hashlib.sha256("/".join(parts).encode()).digest()[:8])
    letters = []
    for _ in range(8):
        number, index = divmod(number, len(KEY_LETTERS))
        letters.append(KEY_LETTERS[index])
    return "".join(letters)


def is_empty(row: Row) -> bool:
    """Whether a record has no content. Users have created many by mistake."""
    return not any(_value(row, name) for name in CONTENT)


class ItemReader:
    """Turns a record into an item."""

    def __init__(self, row: Row, prefix: str, schema: Schema):
        self._row = row
        self._schema = schema
        reftype = _value(row, "reftype")
        self._reftype = TYPING_ERRORS.get(reftype, reftype)
        self._type = ITEM_TYPES.get(self._reftype, "document")
        self._info = schema.types[self._type]
        self._key = make_key(prefix, "item", _value(row, "id"))
        self._fields: dict[str, str] = {}
        self._creators: list[Creator] = []
        self._kept: list[str] = []

    def read(self, folders: Sequence[str], trashed: bool) -> NewItem:
        """The item in these folders."""
        if self._reftype not in EXPORTED_AS:
            self._kept.append(f"tex.referencetype: {self._reftype}")
        self._read_title()
        self._read_creators()
        self._read_date()
        self._read_pages()
        self._read_call_number()
        for column, bases in FIELDS:
            self._read_field(column, bases)
        tags = self._tags()
        note = _value(self._row, "note")
        extra = "\n".join([*([note] if note else []), *self._kept])
        if extra:
            self._fields["extra"] = extra
        created = _time(self._row.get("created")) or datetime.now(UTC).isoformat(timespec="seconds")
        content = ItemContent(
            type=self._type,
            fields=self._fields,
            creators=self._creators,
            tags=tags,
            folders=sorted(folders),
            trashed=trashed,
        )
        return NewItem(self._key, content, created, _time(self._row.get("modified")) or created, self._notes())

    def _set(self, bases: Sequence[str], text: str) -> bool:
        for base in bases:
            name = self._schema.field_for(self._type, base)
            if name and self._fields.get(name, text).casefold() == text.casefold():
                self._fields.setdefault(name, text)
                return True
        return False

    def _keep(self, column: str, text: str) -> None:
        self._kept.append(f"bibliograph3.{column.strip('_')}: {' '.join(text.split())}")

    def _read_field(self, column: str, bases: Sequence[str]) -> None:
        text = html.unescape(_value(self._row, column))
        if text.strip("# ") and not self._set(bases, text):
            self._keep(column, text)

    def _read_title(self) -> None:
        title = _value(self._row, "title")
        subtitle = _value(self._row, "subtitle")
        if self._reftype == "journal":
            title = title or _value(self._row, "journal")
        if subtitle and subtitle.casefold() not in title.casefold():
            separator = "" if not title else " " if title[-1] in ".:?!" else ": "
            title = f"{title}{separator}{subtitle}"
        if title:
            self._set(("title",), title)

    def _read_creators(self) -> None:
        has_editor = bool(_value(self._row, "editor"))
        for column in ("author", "editor", "translator"):
            text = _value(self._row, column)
            if not text:
                continue
            names = read_names(text)
            is_edited = column == "author" and not has_editor and (names.are_editors or self._reftype in EDITED)
            role = "editor" if is_edited else column
            if role not in self._info.creators:
                self._keep(column, text)
                continue
            if names.is_changed:
                self._keep(column, text)
            self._creators += [Creator(role=role, family=family, given=given) for family, given in names.names]

    def _read_date(self) -> None:
        year, month, date = (_value(self._row, name) for name in ("year", "month", "date"))
        if found := _GERMAN_DATE.fullmatch(date):
            day, number = int(found[1]), int(found[2])
            if found[3] == (year or found[3]) and 1 <= number <= 12 and 1 <= day <= 31:
                self._set(("date",), f"{found[3]}-{number:02}-{day:02}")
                if month and read_month(month)[:3] != f"-{number:02}":
                    self._keep("month", month)
                return
        if len(year) == 4 and year.isdecimal() and (rest := read_month(month)):
            year, month = f"{year}{rest}", ""
        if not year:
            year, date = date, ""
        if year:
            self._set(("date",), year)
        if month:
            self._keep("month", month)
        if date and date != _value(self._row, "year"):
            self._keep("date", date)

    def _read_pages(self) -> None:
        pages = _value(self._row, "pages").replace("–", "-")
        is_number = pages.isdecimal() and "numPages" in self._info.fields
        if pages and not self._set(("numPages",) if is_number else ("pages",), pages):
            self._keep("pages", pages)

    def _read_call_number(self) -> None:
        # Many contain only "ja" or the name of a library
        for column in ("key", "lccn"):
            text = _value(self._row, column)
            is_call_number = any(character.isdigit() for character in text)
            if text and not (is_call_number and self._set(("callNumber",), text)):
                self._keep(column, text)

    def _tags(self) -> list[str]:
        category, old_category = _value(self._row, "_category"), _value(self._row, "size")
        # Bibliograph 2 kept categories in `size`. They were revised when they moved to `_category`
        if category and old_category and old_category != category:
            self._keep("size", old_category)
        tags = (category or old_category).split(";")
        keywords = _value(self._row, "keywords")
        if ";" in keywords:
            tags += keywords.split(";")
        elif keywords in (category, old_category):
            tags.append(keywords if keywords == category or not category else "")
        else:
            tags += keywords.split(",")
        return list(dict.fromkeys(tag.strip() for tag in tags if tag.strip()))

    def _notes(self) -> list[str]:
        texts = [note_text(_value(self._row, "annote")) if "<" in _value(self._row, "annote") else ""]
        if not texts[0] and "<" not in _value(self._row, "annote"):
            texts = [_value(self._row, "annote")]
        texts.append(_value(self._row, "contents"))
        return [note_from_text(text) for text in texts if text.strip()]


def read_month(text: str) -> str:
    """`-05` or `-05-01` for a month with or without a day in German or English, or nothing if it is something else."""
    found = re.fullmatch(r"(?:(\d{1,2})\.? )?([^\W\d]+)\.?|(\d{1,2})", text.casefold())
    if not found:
        return ""
    if found[3]:
        return f"-{int(found[3]):02}" if 1 <= int(found[3]) <= 12 else ""
    name = found[2]
    number = MONTHS.get(name[:3]) if name in MONTH_NAMES or len(name) == 3 else None
    if number is None:
        return ""
    day = int(found[1] or 0)
    return f"-{number:02}-{day:02}" if 1 <= day <= 31 else f"-{number:02}"


def _value(row: Row, column: str) -> str:
    return (row.get(column) or "").strip()


def _time(text: str | None) -> str:
    """Time in UTC. MySQL writes `0000-00-00 00:00:00` if it does not know it."""
    return "" if not text or text.startswith("0000") else f"{text.replace(' ', 'T')}+00:00"


# Folders


class FolderTree:
    """The folders of the source, and what becomes of them."""

    def __init__(self, folders: Sequence[Row], links: Sequence[Row], references: Sequence[Row], prefix: str):
        self._prefix = prefix
        self._rows = {_value(row, "id"): row for row in folders}
        self._links: defaultdict[str, set[str]] = defaultdict(set)
        self.lost_links = 0
        """Links to folders that do not exist any more"""
        for link in links:
            if (folder := _value(link, "FolderId")) in self._rows:
                self._links[_value(link, "ReferenceId")].add(folder)
            else:
                self.lost_links += 1
        self._live = {folder for folder in self._rows if self._is_live(folder)}
        shown = {_value(row, "id") for row in references if not (is_empty(row) or _value(row, "markedDeleted") == "1")}
        used = {folder for reference, linked in self._links.items() if reference in shown for folder in linked}
        # Bibliograph 4 has saved searches instead of folders that search. Those that also contain items remain folders
        needed = {folder for folder in self._live if folder in used or not _value(self._rows[folder], "query")}
        self._kept = {above for folder in needed for above in self._path(folder)}

    def _path(self, folder: str) -> list[str]:
        """The folder and all above it that exist."""
        path: list[str] = []
        while folder in self._rows and folder not in path:
            path.append(folder)
            folder = _value(self._rows[folder], "parentId")
        return path

    def _is_live(self, folder: str) -> bool:
        path = self._path(folder)
        is_attached = _value(self._rows[path[-1]], "parentId") in ("", "0")
        return is_attached and all(_value(self._rows[each], "type") != "trash" for each in path)

    def folders(self) -> list[Folder]:
        """The new folders, each after the one above it."""
        ordered = sorted(self._kept, key=lambda folder: (len(self._path(folder)), int(folder)))
        return [
            Folder(key=self._key(folder), version=0, name=self._name(folder), parent=self._parent(folder))
            for folder in ordered
        ]

    def folders_of(self, reference: str) -> list[str]:
        """The keys of the folders that contain a reference."""
        return [self._key(folder) for folder in self._links[reference] & self._live]

    def is_trashed(self, reference: str) -> bool:
        """Whether a reference is only in the trash, or in folders inside it."""
        linked = self._links[reference]
        return bool(linked) and not linked & self._live

    def searches(self) -> tuple[list[tuple[str, str]], list[str]]:
        """Name and text of the searches, and the queries that could not be translated."""
        rows = [self._rows[folder] for folder in sorted(self._live, key=int) if _value(self._rows[folder], "query")]
        names = Counter(_value(row, "label") for row in rows)
        found, problems = [], []
        for row in rows:
            name, query = _value(row, "label"), _value(row, "query")
            if names[name] > 1:
                name = f"{name} ({self._name(_value(row, 'parentId'))})"
            if text := translate_query(query):
                found.append((name, text))
            else:
                problems.append(f"{name}: {query}")
        return found, problems

    def _key(self, folder: str) -> str:
        return make_key(self._prefix, "folder", folder)

    def _name(self, folder: str) -> str:
        return _value(self._rows[folder], "label") or folder

    def _parent(self, folder: str) -> str | None:
        parent = _value(self._rows[folder], "parentId")
        return self._key(parent) if parent in self._rows else None


def translate_query(query: str) -> str:
    """The query of a folder in the language of Bibliograph 4, or nothing if it cannot be translated.

    Words match only at their beginning there, so the results can differ a little.
    """

    def translated(match: re.Match[str]) -> str:
        name, operator, value = match[1].casefold(), match[2].casefold(), match[3].strip("\"'")
        is_open = value.endswith("*") or operator in ("enthält", "beginnt mit")
        conditions.append(f'{SEARCH_FIELDS[name]}:"{value.strip("* ")}{"*" if is_open else ""}"')
        return ""

    conditions: list[str] = []
    rest = _CONDITION.sub(translated, query)
    alternatives = _ALTERNATIVE.findall(rest)
    rest = _ALTERNATIVE.sub("", rest)
    if not conditions or set(rest.casefold().split()) - {"and", "und"} or (alternatives and len(conditions) > 1):
        return ""
    name = conditions[0].partition(":")[0]
    return " OR ".join([" ".join(conditions), *(f'{name}:"{value}"' for value in alternatives)])


# The library


@dataclass
class Report:
    """What was imported."""

    items: int = 0
    trashed: int = 0
    notes: int = 0
    folders: int = 0
    searches: int = 0
    present: int = 0
    """Items that were in the library already, or that a user has deleted there"""
    empty: int = 0
    lost_links: int = 0
    types: Counter[str] = field(default_factory=Counter)
    empty_searches: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        lines = [
            f"Items:             {self.items}, of these in the trash: {self.trashed}",
            f"  by type:         {', '.join(f'{name} {number}' for name, number in self.types.most_common())}",
            f"Notes:             {self.notes}",
            f"Folders:           {self.folders}",
            f"Saved searches:    {self.searches}",
            f"Already imported:  {self.present}",
            f"Empty records:     {self.empty} (left out)",
            f"Broken links:      {self.lost_links} (left out)",
            f"Searches without results (left out): {', '.join(self.empty_searches) or 'none'}",
            *(f"Problem: {problem}" for problem in self.problems),
        ]
        return "\n".join(lines)


def _plugin_module(plugin: str, module: str) -> ModuleType:
    """A module of a plugin, without starting the plugin."""
    for name, path in (("bibliograph_plugins", []), (f"bibliograph_plugins.{plugin}", [ROOT / "plugins" / plugin])):
        if name not in sys.modules:
            package = ModuleType(name)
            package.__path__ = [str(each / "server") for each in path]
            sys.modules[name] = package
    return importlib.import_module(f"bibliograph_plugins.{plugin}.{module}")


def built_in_schema() -> Schema:
    """Types and fields of our own libraries."""
    return Schema.model_validate_json((ROOT / "plugins/references/server/schema.json").read_text(encoding="utf-8"))


def import_dump(dump: Path, prefix: str, library: Path, dry_run: bool = False) -> Report:
    """Import a database.

    Args:
        dump: File written by `mysqldump`
        prefix: Beginning of the names of the tables
        library: File of the library
        dry_run: Write nothing, only report

    Raises:
        ImportFailed: If this is not possible. The library stays as it was
    """
    folders = read_table(dump, f"{prefix}_data_Folder")
    references = read_table(dump, f"{prefix}_data_Reference")
    links = read_table(dump, f"{prefix}_join_Folder_Reference")
    if not library.is_file():
        raise ImportFailed(f"There is no library {library}. Create it in Bibliograph first")
    with closing(sqlite3.connect(library, timeout=30, isolation_level=None)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        _check_version(connection)
        if not dry_run:
            _back_up(connection, library)
        connection.execute("BEGIN IMMEDIATE")
        try:
            report = _write(connection, FolderTree(folders, links, references, prefix), references, prefix)
            connection.execute("ROLLBACK" if dry_run else "COMMIT")
        except BaseException:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
    return report


def _check_version(connection: sqlite3.Connection) -> None:
    try:
        row = connection.execute("SELECT version FROM schema_versions WHERE component = 'references'").fetchone()
    except sqlite3.DatabaseError as error:
        raise ImportFailed(f"This is not the file of a library: {error}") from error
    if row is None or row[0] != SCHEMA_VERSION:
        found = "none" if row is None else row[0]
        raise ImportFailed(f"The library has version {found} of its tables, but this script needs {SCHEMA_VERSION}")
    if connection.execute("SELECT remote_version FROM references_state").fetchone()[0]:
        raise ImportFailed("The content of this library belongs to another system")


def _back_up(connection: sqlite3.Connection, library: Path) -> None:
    target = library.with_name(f"{library.name}.{datetime.now(UTC):%Y%m%dT%H%M%S}.bak")
    with closing(sqlite3.connect(target)) as copy:
        connection.backup(copy)


def _write(connection: sqlite3.Connection, tree: FolderTree, references: Sequence[Row], prefix: str) -> Report:
    schema = built_in_schema()
    copy = _plugin_module("references", "copy").Copy(connection, schema)
    report = Report(lost_links=tree.lost_links)
    deleted = {tuple(row) for row in connection.execute("SELECT kind, key FROM references_deleted")}
    present_items = {row["key"] for row in connection.execute("SELECT key FROM references_items")}
    present_folders = {row["key"] for row in connection.execute("SELECT key FROM references_folders")}
    version = copy.next_version()

    for folder in tree.folders():
        if folder.key in present_folders or ("folder", folder.key) in deleted:
            continue
        if folder.parent and folder.parent not in present_folders:
            folder.parent = None  # A user has deleted the folder above it
        folder.version = version
        copy.put_folder(folder, 0)
        present_folders.add(folder.key)
        report.folders += 1

    new_keys: set[str] = set()
    for row in references:
        reference = _value(row, "id")
        if is_empty(row):
            report.empty += 1
            continue
        trashed = _value(row, "markedDeleted") == "1" or tree.is_trashed(reference)
        in_folders = [key for key in tree.folders_of(reference) if key in present_folders]
        item = ItemReader(row, prefix, schema).read(in_folders, trashed)
        if item.key in new_keys:
            raise ImportFailed(f"The key {item.key} occurs twice")
        if item.key in present_items or ("item", item.key) in deleted:
            report.present += 1
            continue
        new_keys.add(item.key)
        copy.put_item(item.key, item.content, version, 0, item.created, item.modified)
        for number, text in enumerate(item.notes):
            # Not in the trash itself, so that it comes back together with the item
            note = ItemContent(type="note", parent=item.key, fields={"note": text})
            key = make_key(prefix, "note", reference, str(number))
            copy.put_item(key, note, version, 0, item.created, item.modified)
        report.items += 1
        report.trashed += trashed
        report.notes += len(item.notes)
        report.types[item.content.type] += 1

    _write_searches(connection, tree, copy.find, schema, report)
    return report


def _write_searches(
    connection: sqlite3.Connection, tree: FolderTree, find: object, schema: Schema, report: Report
) -> None:
    """Save the searches that find something."""
    assert callable(find)
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'search_saved'").fetchone():
        report.problems.append("Searches were not imported, because the plugin 'search' is off")
        return
    language = _plugin_module("search", "language").Language()
    present = {row["name"] for row in connection.execute("SELECT name FROM search_saved")}
    searches, problems = tree.searches()
    report.problems += [f"This query could not be translated: {problem}" for problem in problems]
    for name, text in searches:
        if name in present:
            continue
        if not find(ItemQuery(limit=1), language.parse(text, schema), [], None).total:
            report.empty_searches.append(name)
            continue
        connection.execute("INSERT INTO search_saved VALUES (?, ?, ?)", (new_key(), name, text))
        present.add(name)
        report.searches += 1


def main(arguments: list[str] | None = None) -> int:
    """Run the import and return the exit code."""
    parser = argparse.ArgumentParser(description="Import a database of Bibliograph 3 into a library of Bibliograph 4")
    parser.add_argument("dump", type=Path, help="file written by mysqldump")
    parser.add_argument("prefix", help="beginning of the names of the tables, such as 'baer'")
    parser.add_argument("library", type=Path, help="file of the library, such as data/libraries/example.db")
    parser.add_argument("--dry-run", action="store_true", help="write nothing, only report")
    options = parser.parse_args(arguments)
    try:
        report = import_dump(options.dump, options.prefix, options.library, options.dry_run)
    except (ImportFailed, OSError, sqlite3.Error, UnicodeDecodeError) as error:
        print(error, file=sys.stderr)
        return 1
    print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
