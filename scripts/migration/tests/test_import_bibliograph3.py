"""Tests of the import from Bibliograph 3, with a small dump in the format of `mysqldump`."""

import sqlite3
from pathlib import Path

import pytest
from bibliograph.library_api import Item, ItemQuery, LibraryContent, LibraryStore

from conftest import StartApp
from scripts.migration.import_bibliograph3 import (
    ROOT,
    ImportFailed,
    import_dump,
    make_key,
    read_month,
    read_names,
    translate_query,
)

FOLDER = ("id", "parentId", "label", "type", "query", "markedDeleted")
REFERENCE = (
    *("id", "created", "modified", "reftype", "author", "editor", "title", "subtitle", "year", "month", "journal"),
    *("address", "keywords", "location", "price", "annote", "_category", "size", "markedDeleted"),
)
LINK = ("id", "FolderId", "ReferenceId")

FOLDERS: list[dict[str, str]] = [
    {"id": "1", "parentId": "0", "label": "Room"},
    {"id": "2", "parentId": "0", "label": "Trash", "type": "trash"},
    {"id": "3", "parentId": "1", "label": "Shelf"},
    {"id": "4", "parentId": "1", "label": "Law", "query": 'location = "429" and category = "*Law*"'},
    {"id": "5", "parentId": "1", "label": "Nothing", "query": 'category = "Nothing"'},
    {"id": "6", "parentId": "2", "label": "Old"},
    {"id": "7", "parentId": "99", "label": "Lost"},
    {"id": "8", "parentId": "1", "label": "Strange", "query": "something else"},
    {"id": "9", "parentId": "1", "label": "With items", "query": 'category = "Law"'},
]
REFERENCES: list[dict[str, str]] = [
    {
        "id": "1",
        "reftype": "book",
        "author": "O'Neill, Ann; von Berg, Bo",
        "title": "One; (two)",
        "year": "2001",
        "subtitle": "A \\ story",
        "address": "Berlin",
        "location": "429",
        "_category": "Law",
        "size": "Old law",
        "keywords": "Court; Judge",
        "price": "9&#8364;",
        "annote": "<p>First &amp; last</p>",
        "created": "2009-06-10 16:52:08",
        "modified": "2010-01-02 03:04:05",
    },
    {"id": "2", "reftype": "collection", "author": "Editor, Eve", "title": "Two", "year": "2002", "month": "Mai"},
    {"id": "3", "reftype": "article", "title": "Three", "journal": "Journal", "markedDeleted": "1"},
    {"id": "4", "reftype": "book", "title": "Four", "annote": "Text"},
    {"id": "5", "reftype": "article", "year": "2006"},
]
LINKS: list[dict[str, str]] = [
    *({"id": "1", "FolderId": "3", "ReferenceId": "1"}, {"id": "2", "FolderId": "9", "ReferenceId": "2"}),
    *({"id": "3", "FolderId": "6", "ReferenceId": "4"}, {"id": "4", "FolderId": "77", "ReferenceId": "1"}),
]


def _table(name: str, columns: tuple[str, ...], rows: list[dict[str, str]]) -> str:
    def literal(text: str | None) -> str:
        if text is None:
            return "NULL"
        return text if text.isdigit() else "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"

    definition = "".join(f"  `{column}` text DEFAULT NULL,\n" for column in columns)
    values = ",".join(f"({','.join(literal(row.get(column)) for column in columns)})" for row in rows)
    return f"CREATE TABLE `{name}` (\n{definition}  PRIMARY KEY (`id`)\n) ENGINE=MyISAM;\nINSERT INTO `{name}` VALUES {values};\n"


@pytest.fixture
def dump(tmp_path: Path) -> Path:
    """A dump with the tables of `x`, and one of another database whose name begins in the same way."""
    file = tmp_path / "dump.sql"
    file.write_text(
        _table("x_data_Folder", FOLDER, FOLDERS)
        + _table("x_data_Reference", REFERENCE, REFERENCES)
        + _table("x_data_Reference_old", REFERENCE, REFERENCES)
        + _table("x_join_Folder_Reference", LINK, LINKS),
        encoding="utf-8",
    )
    return file


class Library:
    """An empty library in a running application."""

    def __init__(self, start_app: StartApp, tmp_path: Path):
        self.app = start_app("search")
        self.app.core.libraries.add("test", "Test")
        self.file = tmp_path / "data" / "libraries" / "test.db"

    @property
    def content(self) -> LibraryContent:
        """What users see."""
        return self.app.core.services.one(LibraryStore).open("test", None)

    def item(self, reference: str) -> Item:
        """The item for a record."""
        [item] = self.content.get([make_key("x", "item", reference)])
        return item


@pytest.fixture
def library(start_app: StartApp, tmp_path: Path) -> Library:
    """See `Library`."""
    return Library(start_app, tmp_path)


def test_items(library: Library, dump: Path) -> None:
    report = import_dump(dump, "x", library.file)
    assert (report.items, report.trashed, report.notes, report.empty, report.lost_links) == (4, 2, 2, 1, 1)

    book = library.item("1")
    assert book.type == "book"
    assert book.fields == {
        "title": "One; (two): A \\ story",
        "date": "2001",
        "place": "Berlin",
        "archiveLocation": "429",
        "extra": "bibliograph3.price: 9€\nbibliograph3.size: Old law",
    }
    assert [(each.role, each.family, each.given) for each in book.creators] == [
        ("author", "O'Neill", "Ann"),
        ("author", "von Berg", "Bo"),
    ]
    assert book.tags == ["Law", "Court", "Judge"]
    assert (book.created, book.modified) == ("2009-06-10T16:52:08+00:00", "2010-01-02T03:04:05+00:00")
    [note] = library.content.children([book.key])
    assert note.fields["note"] == "<p>First &amp; last</p>"

    collection = library.item("2")
    assert collection.fields["date"] == "2002-05"
    assert collection.fields["extra"] == "tex.referencetype: collection"
    assert [each.role for each in collection.creators] == ["editor"]


def test_trash(library: Library, dump: Path) -> None:
    import_dump(dump, "x", library.file)
    assert library.item("3").trashed
    in_trash_folder = library.item("4")
    assert in_trash_folder.trashed and not in_trash_folder.folders
    # The note comes back together with the item
    assert library.content.children([in_trash_folder.key])


@pytest.mark.skipif(not (ROOT / "plugins" / "search").is_dir(), reason="The plugin 'search' is optional")
def test_folders_and_searches(library: Library, dump: Path) -> None:
    report = import_dump(dump, "x", library.file)
    folders = {folder.key: folder for folder in library.content.folders()}
    paths = {(folder.name, folders[folder.parent].name if folder.parent else "") for folder in folders.values()}
    assert paths == {("Room", ""), ("Shelf", "Room"), ("With items", "Room")}
    assert library.content.count_by_folder() == {make_key("x", "folder", "3"): 1, make_key("x", "folder", "9"): 1}

    with sqlite3.connect(library.file) as connection:
        searches = dict(connection.execute("SELECT name, text FROM search_saved"))
    assert searches == {"Law": 'archiveLocation:"429" tag:"Law*"', "With items": 'tag:"Law"'}
    assert library.content.find(ItemQuery(search=searches["Law"])).total == 1
    assert report.empty_searches == ["Nothing"]
    assert report.problems == ["This query could not be translated: Strange: something else"]


def test_second_run_changes_nothing(library: Library, dump: Path) -> None:
    import_dump(dump, "x", library.file)
    book = library.item("1")
    library.content.delete({book.key: book.version})
    report = import_dump(dump, "x", library.file)
    assert (report.items, report.folders, report.searches, report.present) == (0, 0, 0, 4)
    assert not library.content.get([book.key])


def test_dry_run(library: Library, dump: Path) -> None:
    assert import_dump(dump, "x", library.file, dry_run=True).items == 4
    assert library.content.find(ItemQuery()).total == 0
    assert not list(library.file.parent.glob("*.bak"))


def test_backup(library: Library, dump: Path) -> None:
    import_dump(dump, "x", library.file)
    [backup] = library.file.parent.glob("test.db.*.bak")
    with sqlite3.connect(backup) as connection:
        assert connection.execute("SELECT count(*) FROM references_items").fetchone()[0] == 0


def test_problems(library: Library, dump: Path, tmp_path: Path) -> None:
    with pytest.raises(ImportFailed, match="does not contain"):
        import_dump(dump, "y", library.file)
    with pytest.raises(ImportFailed, match="no library"):
        import_dump(dump, "x", tmp_path / "missing.db")
    with pytest.raises(ImportFailed, match="not the file of a library"):
        import_dump(dump, "x", dump)


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Family, Given", [("Family", "Given")]),
        ("Jarass, Hans D./ Pieroth, Bodo", [("Jarass", "Hans D."), ("Pieroth", "Bodo")]),
        ("Zweigert, Konrad and Kötz, Hein", [("Zweigert", "Konrad"), ("Kötz", "Hein")]),
        ("Slawner, Karen\\Denham, Mark E", [("Slawner", "Karen"), ("Denham", "Mark E")]),
        ("Pfarr, Heide\\nKocher, Eva", [("Pfarr", "Heide"), ("Kocher", "Eva")]),
        ("Helduser, Urte u.a", [("Helduser", "Urte")]),
        ("Bielefeldt, Heiner; (Berlin)", [("Bielefeldt", "Heiner")]),
        ("Ministerium für Arbeit, Soziales", [("Ministerium für Arbeit, Soziales", None)]),
        ("Women's Legal Education and Action Fund", [("Women's Legal Education and Action Fund", None)]),
        ("Blätter für Politik Heft 3/13", [("Blätter für Politik Heft 3/13", None)]),
    ],
)
def test_names(text: str, names: list[tuple[str, str | None]]) -> None:
    assert read_names(text).names == names


def test_marked_editors() -> None:
    names = read_names("Lugar, Rosa (Hg.)")
    assert names.names == [("Lugar", "Rosa")] and names.are_editors and names.is_changed


@pytest.mark.parametrize(
    ("text", "result"),
    [("Mai", "-05"), ("30. September", "-09-30"), ("8", "-08"), ("88", ""), ("März/April", ""), ("Septenber", "")],
)
def test_months(text: str, result: str) -> None:
    assert read_month(text) == result


@pytest.mark.parametrize(
    ("query", "result"),
    [
        ('category = "*Rechtsratgeber*"', 'tag:"Rechtsratgeber*"'),
        ('Standort ist 427 und Category ist "A/B"', 'archiveLocation:"427" tag:"A/B"'),
        ("location = 429 category = '*ADR post*'", 'archiveLocation:"429" tag:"ADR post*"'),
        ("category enthält gerichte", 'tag:"gerichte*"'),
        ('category = "Recht" OR "Soziologie"', 'tag:"Recht" OR tag:"Soziologie"'),
        ("nonsense", ""),
    ],
)
def test_queries(query: str, result: str) -> None:
    assert translate_query(query) == result
