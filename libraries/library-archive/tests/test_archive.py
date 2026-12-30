"""Tests of the archive: what was written comes back, and damaged or malicious files are refused."""

import json
import zipfile
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from library_archive import ArchiveError, ArchiveReader, ArchiveWriter, Creator, File, Folder, Item, Json, Name
from lxml import etree

TIME = ("2009-06-10T16:52:08+00:00", "2010-01-02T03:04:05+00:00")
"""Created and modified"""
RELATED: Json = {"predicate": "http://purl.org/dc/elements/1.1/relation", "kind": "item", "object": "SECTION2"}
FOLDERS = [Folder("FOLDER22", "Room & more"), Folder("FOLDER33", "Shelf", "FOLDER22")]
NAMES = [Name("https://orcid.org/0000-0001", "person", "Smith, Ann", "the first one")]
BOOK = Item(
    "BOOK2222",
    "book",
    *TIME,
    fields={"title": "A <b>title</b>\x07", "publisher": "Press", "place": "Berlin", "ISBN": "123", "series": "Green"},
    pids={"publisher": ["https://example.org/press"]},
    creators=[
        Creator("author", "Smith", "Ann", ["https://orcid.org/0000-0001"]),
        Creator("translator", "United Nations"),
        Creator("author", "Nobody", ""),
    ],
    tags=["One", "Zwei & drei"],
    folders=["FOLDER22", "FOLDER33"],
    statements=[RELATED],
)
SECTION = Item(
    "SECTION2",
    "bookSection",
    *TIME,
    fields={"title": "Chapter", "bookTitle": "The book", "volume": "2", "url": "https://example.org/?a=1&b=2"},
)
NOTE = Item("NOTE2222", "note", *TIME, parent="BOOK2222", fields={"note": "<p>Ü\u2028</p>"})
ATTACHMENT = Item(
    "FILE2222",
    "attachment",
    *TIME,
    parent="BOOK2222",
    fields={"title": "Full text", "filename": "100% a#b.txt"},
    file=File("100% a#b.txt", "text/plain"),
)
LINK = Item("LINK2222", "attachment", *TIME, parent="BOOK2222", fields={"url": "https://example.org"})
TRASHED = Item("GONE2222", "document", *TIME, fields={"title": "Gone"}, trashed=True)
BELOW = Item("GONE3333", "note", *TIME, parent="GONE2222", fields={"note": "Below"})
ITEMS = [BOOK, SECTION, TRASHED, NOTE, ATTACHMENT, LINK, BELOW]


@pytest.fixture
def archive(tmp_path: Path) -> Path:
    """An archive with a bit of everything."""
    source = tmp_path / "source"
    source.write_text("content")
    path = tmp_path / "library.zip"
    with ArchiveWriter(path, "books", "Books", {"bookTitle": "publicationTitle"}) as writer:
        for folder in FOLDERS:
            writer.add_folder(folder)
        for name in NAMES:
            writer.add_name(name)
        for item in ITEMS:
            writer.add_item(item, source if item.file else None)
        writer.add_part("search", [{"name": "Law"}])
        writer.finish()
    return path


def changed(archive: Path, change: Callable[[dict[str, bytes]], None]) -> Path:
    """A copy of the archive with other files."""
    with zipfile.ZipFile(archive) as source:
        files = {name: source.read(name) for name in source.namelist()}
    change(files)
    path = archive.with_name("changed.zip")
    with zipfile.ZipFile(path, "w") as target:
        for name, content in files.items():
            target.writestr(name, content)
    return path


def read_everything(path: Path, max_size: int = 1_000_000) -> None:
    with ArchiveReader(path, max_size) as reader:
        list(reader.folders())
        list(reader.names())
        for item in reader.items():
            if item.file:
                with reader.open_file(item):
                    pass
        for part in reader.manifest.parts:
            reader.part(part)


def test_everything_comes_back(archive: Path) -> None:
    with ArchiveReader(archive) as reader:
        manifest = reader.manifest
        assert (manifest.library_id, manifest.library_name, manifest.parts) == ("books", "Books", ["search"])
        assert list(reader.folders()) == FOLDERS
        assert list(reader.names()) == NAMES
        items = list(reader.items())
        assert reader.part("search") == [{"name": "Law"}]
        [attachment] = [item for item in items if item.file]
        with reader.open_file(attachment) as path:
            assert path.read_text() == "content"
        assert not path.exists()
    assert attachment.file and attachment.file.md5 == "9a0364b9e99bb480dd25e1f0284c8555"
    expected = [replace(item, file=attachment.file) if item.file else item for item in ITEMS]
    assert items == expected


def test_items_have_the_form_of_zotero(archive: Path) -> None:
    with zipfile.ZipFile(archive) as content:
        lines = [json.loads(line) for line in content.read("items.jsonl").splitlines()]
        assert content.read("files/FILE2222/100% a#b.txt") == b"content"
    book = lines[0]
    assert book["itemType"] == "book" and book["collections"] == ["FOLDER22", "FOLDER33"]
    assert book["creators"][:2] == [
        {"creatorType": "author", "firstName": "Ann", "lastName": "Smith"},
        {"creatorType": "translator", "name": "United Nations"},
    ]
    assert lines[4]["linkMode"] == "imported_file" and lines[4]["parentItem"] == "BOOK2222"


def test_nothing_is_left_after_a_failure(tmp_path: Path) -> None:
    path = tmp_path / "library.zip"
    with pytest.raises(OSError), ArchiveWriter(path, "books", "Books") as writer:
        writer.add_item(ATTACHMENT, tmp_path / "missing")
    assert not path.exists()


def _set(name: str, content: bytes) -> Callable[[dict[str, bytes]], None]:
    return lambda files: files.update({name: content})


def _drop(name: str) -> Callable[[dict[str, bytes]], None]:
    def change(files: dict[str, bytes]) -> None:
        del files[name]

    return change


def _manifest(**values: Json) -> Callable[[dict[str, bytes]], None]:
    def change(files: dict[str, bytes]) -> None:
        files["manifest.json"] = json.dumps({**json.loads(files["manifest.json"]), **values}).encode()

    return change


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (_set("files/FILE2222/100% a#b.txt", b"changed"), "was changed"),
        (_drop("files/FILE2222/100% a#b.txt"), "is missing"),
        (_drop("manifest.json"), "not the archive"),
        (_drop("items.jsonl"), "is missing"),
        (_set("../evil.txt", b""), "unexpected file"),
        (_set("files/FILE2222/../../evil", b""), "unexpected file"),
        (_set("files/FILE2222/a\\b", b""), "unexpected file"),
        (_set("/etc/passwd", b""), "unexpected file"),
        (_set("parts/Search.json", b"[]"), "unexpected file"),
        (_set("items.jsonl", b""), "0 lines instead of 7"),
        (_set("items.jsonl", b"{"), "not JSON"),
        (_set("items.jsonl", b"[" * 100_000), "not JSON"),
        (_set("items.jsonl", b"[]\n"), "no object"),
        (_set("items.jsonl", b'{"key": 1}\n'), "wrong form"),
        (_set("folders.jsonl", b'{"key": "A", "name": null}\n'), "wrong form"),
        (_set("parts/search.json", b"\xff"), "not JSON"),
        (_manifest(version=2), "newer version"),
        (_manifest(format="other"), "not the archive"),
        (_manifest(numbers={}), "wrong form"),
        (_manifest(parts=["../search"]), "wrong name"),
        (_set("folders.jsonl", b" " * 1_000_000), "too large"),
    ],
)
def test_damaged_archives(archive: Path, change: Callable[[dict[str, bytes]], None], message: str) -> None:
    with pytest.raises(ArchiveError, match=message):
        read_everything(changed(archive, change))


def test_other_files(archive: Path, tmp_path: Path) -> None:
    text = tmp_path / "text.zip"
    text.write_text("no archive")
    cut = tmp_path / "cut.zip"
    cut.write_bytes(archive.read_bytes()[:-200])
    for path in (text, cut):
        with pytest.raises(ArchiveError, match="not a ZIP file"):
            read_everything(path)
    broken = bytearray(archive.read_bytes())
    broken[60:90] = bytes(30)
    cut.write_bytes(broken)
    with pytest.raises(ArchiveError):
        read_everything(cut)


def test_file_for_zotero(archive: Path) -> None:
    with zipfile.ZipFile(archive) as content:
        root = etree.fromstring(content.read("library.rdf"))
    names = {prefix: address for prefix, address in root.nsmap.items() if prefix}

    def find(path: str) -> list[str]:
        return [str(each) for each in root.xpath(path, namespaces=names)]

    book = "//bib:Book[@rdf:about='#item_BOOK2222']"
    assert find(f"{book}/dc:title/text()") == ["A <b>title</b>"]
    assert find(f"{book}/dc:publisher//foaf:name/text()") == ["Press"]
    assert find(f"{book}/dc:publisher//vcard:locality/text()") == ["Berlin"]
    assert find(f"{book}/dcterms:isPartOf/bib:Series/dc:title/text()") == ["Green"]
    assert find(f"{book}/bib:authors/rdf:Seq/rdf:li/foaf:Person/foaf:surname/text()") == ["Smith", "Nobody"]
    assert find(f"{book}/z:translators//foaf:surname/text()") == ["United Nations"]
    assert find(f"{book}/dc:relation/@rdf:resource") == ["#item_SECTION2"]
    assert find(f"{book}/dcterms:isReferencedBy/@rdf:resource") == ["#item_NOTE2222"]
    assert find(f"{book}/link:link/@rdf:resource") == ["#item_FILE2222", "#item_LINK2222"]
    assert find("//z:Attachment/z:path/@rdf:resource") == ["files/FILE2222/100%25%20a%23b.txt"]
    section = "//bib:BookSection"
    assert find(f"{section}/dcterms:isPartOf/bib:Book/dc:title/text()") == ["The book"]
    assert find(f"{section}/dc:identifier/dcterms:URI/rdf:value/text()") == ["https://example.org/?a=1&b=2"]
    assert find("//z:Collection[@rdf:about='#collection_FOLDER22']/dcterms:hasPart/@rdf:resource") == [
        "#collection_FOLDER33",
        "#item_BOOK2222",
    ]
    # The trash, and what is below it
    assert not find("//*[contains(@rdf:about, 'GONE')]/@rdf:about")


def test_similar_fields_for_zotero(tmp_path: Path) -> None:
    path = tmp_path / "a.zip"
    general_fields = {"sessionTitle": "publicationTitle"}
    with ArchiveWriter(path, "a", "A", general_fields) as writer:
        writer.add_item(Item("TALK2222", "presentation", *TIME, fields={"title": "Talk", "sessionTitle": "Session"}))
        writer.add_item(Item("NORM2222", "standard", *TIME, fields={"versionNumber": "2", "edition": "3"}))
        writer.add_item(Item("CODE2222", "computerProgram", *TIME, fields={"versionNumber": "4"}))
        writer.finish()
    with zipfile.ZipFile(path) as content:
        text = content.read("library.rdf").decode()
    assert "<dc:title>Talk</dc:title>" in text and "<prism:publicationName>Session</prism:publicationName>" in text
    assert "<prism:edition>3</prism:edition>" in text and "<z:versionNumber>2</z:versionNumber>" in text
    assert "<prism:edition>4</prism:edition>" in text
