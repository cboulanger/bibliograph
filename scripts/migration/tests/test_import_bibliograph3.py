"""Tests of the import from Bibliograph 3, with a small dump in the format of `mysqldump`."""

import time
from dataclasses import dataclass
from pathlib import Path

import pytest
from bibliograph.library_api import Creator, ItemContent, ItemQuery, LibraryStore
from library_archive import ArchiveReader, Folder, Item, Json, Manifest

from conftest import StartApp
from scripts.migration.import_bibliograph3 import (
    ROOT,
    ImportFailed,
    Report,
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


@dataclass
class Archive:
    """What the archive of the dump contains."""

    manifest: Manifest
    folders: list[Folder]
    items: list[Item]
    searches: Json
    report: Report

    def item(self, reference: str) -> Item:
        """The item for a record."""
        [item] = [each for each in self.items if each.key == make_key("x", "item", reference)]
        return item

    def notes(self, reference: str) -> list[Item]:
        """The notes of a record."""
        return [each for each in self.items if each.parent == make_key("x", "item", reference)]


@pytest.fixture
def archive(dump: Path, tmp_path: Path) -> Archive:
    """See `Archive`."""
    path = tmp_path / "x.zip"
    report = import_dump(dump, "x", path)
    with ArchiveReader(path, 1_000_000) as reader:
        return Archive(reader.manifest, list(reader.folders()), list(reader.items()), reader.part("search"), report)


def test_items(archive: Archive) -> None:
    report = archive.report
    assert (report.items, report.trashed, report.notes, report.empty, report.lost_links) == (4, 2, 2, 1, 1)
    assert (archive.manifest.library_id, archive.manifest.library_name) == ("x", "x")

    book = archive.item("1")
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
    assert book.folders == [make_key("x", "folder", "3")]
    assert (book.created, book.modified) == ("2009-06-10T16:52:08+00:00", "2010-01-02T03:04:05+00:00")
    [note] = archive.notes("1")
    assert note.fields["note"] == "<p>First &amp; last</p>"

    collection = archive.item("2")
    assert collection.fields["date"] == "2002-05"
    assert collection.fields["extra"] == "tex.referencetype: collection"
    assert [each.role for each in collection.creators] == ["editor"]


def test_trash(archive: Archive) -> None:
    assert archive.item("3").trashed
    in_trash_folder = archive.item("4")
    assert in_trash_folder.trashed and not in_trash_folder.folders
    # The note comes back together with the item
    [note] = archive.notes("4")
    assert not note.trashed


def test_folders_and_searches(archive: Archive) -> None:
    names = {folder.key: folder.name for folder in archive.folders}
    paths = {(folder.name, names[folder.parent] if folder.parent else "") for folder in archive.folders}
    assert paths == {("Room", ""), ("Shelf", "Room"), ("With items", "Room")}
    assert archive.searches == [
        {"name": "Law", "text": 'archiveLocation:"429" tag:"Law*"'},
        {"name": "With items", "text": 'tag:"Law"'},
    ]
    assert archive.report.empty_searches == ["Nothing"]
    assert archive.report.problems == ["This query could not be translated: Strange: something else"]


def test_another_run_gives_the_same(dump: Path, tmp_path: Path, archive: Archive) -> None:
    import_dump(dump, "x", tmp_path / "again.zip")
    with ArchiveReader(tmp_path / "again.zip", 1_000_000) as reader:
        again = {item.key: item for item in reader.items()}
    # Records without a time get the present one
    assert again.keys() == {item.key for item in archive.items}
    assert again[archive.item("1").key] == archive.item("1")


def test_problems(dump: Path, tmp_path: Path) -> None:
    target = tmp_path / "x.zip"
    with pytest.raises(ImportFailed, match="does not contain"):
        import_dump(dump, "y", target)
    assert import_dump(dump, "x", target, dry_run=True).items == 4
    assert not target.exists()
    target.write_text("something else")
    with pytest.raises(ImportFailed, match="exists already"):
        import_dump(dump, "x", target)
    assert target.read_text() == "something else"


@pytest.mark.skipif(
    not all((ROOT / "plugins" / plugin).is_dir() for plugin in ("library_archive", "search")),
    reason="These plugins are optional",
)
def test_import_into_bibliograph(dump: Path, tmp_path: Path, start_app: StartApp) -> None:
    path = tmp_path / "x.zip"
    import_dump(dump, "x", path)
    app = start_app("library_archive", "search")
    admin = app.login("admin")
    uploads = "/api/v1/plugins/library_archive/uploads"
    upload = admin.post(uploads).json()["id"]
    admin.put(f"{uploads}/{upload}", params={"offset": 0}, content=path.read_bytes()).raise_for_status()
    started = admin.post(f"{uploads}/{upload}/import", json={"id": "new", "name": "New"})
    started.raise_for_status()
    for _ in range(1500):
        job = app.core.jobs.manager.store.get(started.json()["job"])
        if job and job.finished:
            break
        time.sleep(0.02)
    assert job and job.result == {"library": "new", "items": 4, "adapted": 0, "missing_plugins": []}
    content = app.core.services.one(LibraryStore).open("new", None)
    assert content.find(ItemQuery(search='archiveLocation:"429" tag:"Law*"')).total == 1
    assert content.count_by_folder() == {make_key("x", "folder", "3"): 1, make_key("x", "folder", "9"): 1}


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
    translated = translate_query(query)
    assert (translated.text if translated else "") == result


@pytest.mark.parametrize(
    ("query", "is_found"),
    [
        ('category = "*recht*"', True),
        ('category = "Buergerliches Recht"', False),
        ('category = "burgerliches recht" and location = "429"', True),
        ('category = "Recht" and location = "430"', False),
        ('category = "Nothing" OR "Recht"', True),
        ('author = "Berg"', True),
    ],
)
def test_results(query: str, is_found: bool) -> None:
    creators = [Creator(role="author", family="von Berg", given="Bo")]
    item = ItemContent(
        type="book", fields={"archiveLocation": "429"}, tags=["Bürgerliches Recht/BGB"], creators=creators
    )
    translated = translate_query(query)
    assert translated and translated.finds(item) is is_found
