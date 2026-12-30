"""Tests of `LibraryStore.fill`: a new library gets its whole content at once, with given keys and dates."""

from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path

import pytest
from bibliograph.errors import Conflict, InvalidRequest
from bibliograph.library_api import (
    Creator,
    Entity,
    EntityKind,
    Folder,
    ItemChange,
    ItemFile,
    ItemQuery,
    LibraryStore,
    OriginalItem,
    SnapshotsChanged,
)
from bibliograph.testing import RunningApp

from conftest import StartApp

ORCID = "https://orcid.org/0000-0002-1825-0097"
CREATED, MODIFIED = "2009-06-10T18:52:08+02:00", "2010-01-02T03:04:05Z"
FOLDERS = [Folder(key="BELOW", version=7, name="Below", parent="ABOVE"), Folder(key="ABOVE", version=0, name="Above")]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    """An application with an empty library."""
    app = start_app()
    app.core.libraries.add("new", "New")
    return app


def original(key: str, kind: str = "book", **values: object) -> OriginalItem:
    content = ItemChange.model_validate({"key": key, "type": kind, "fields": {"title": key}, **values})
    return OriginalItem(content, CREATED, MODIFIED)


def attachment(key: str, opener: Callable[[], AbstractContextManager[ItemFile]]) -> OriginalItem:
    item = original(key, "attachment", parent="BOOK", fields={"title": "Text", "filename": "old name"})
    return OriginalItem(item.content, CREATED, MODIFIED, opener)


def fill(app: RunningApp, items: Sequence[OriginalItem], folders: Sequence[Folder] = FOLDERS) -> None:
    entity = Entity(pid=ORCID, kind=EntityKind.PERSON, name="Carberry, Josiah")
    app.core.services.one(LibraryStore).fill("new", folders, items, [entity])


def test_content_keeps_keys_and_dates(app: RunningApp, tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.write_text("content")

    @contextmanager
    def opener() -> Iterator[ItemFile]:
        # At this moment, the attachment is not in the library yet, and nothing may delete its file
        app.core.events.emit(SnapshotsChanged(library="new"))
        yield ItemFile(source, "a/b.txt", "text/plain")

    creator = Creator(role="author", family="C.", given="J.", pids=[ORCID])
    fill(
        app,
        [
            original("BOOK", folders=["BELOW"], creators=[creator]),
            original("GONE", trashed=True),
            original("NOTE", "note", parent="BOOK", fields={"note": "<p>Text</p>"}, trashed=True),
            attachment("FILE2222", opener),
        ],
    )
    content = app.core.services.one(LibraryStore).open("new", None)
    [book, gone, note, file] = content.get(["BOOK", "GONE", "NOTE", "FILE2222"])
    assert (book.created, book.modified) == ("2009-06-10T16:52:08+00:00", "2010-01-02T03:04:05+00:00")
    assert book.folders == ["BELOW"] and book.creators[0].name == "Carberry, Josiah"
    assert gone.trashed and note.trashed and note.parent == "BOOK"
    assert file.fields == {"title": "Text", "filename": "a_b.txt"}
    with content.open_file("FILE2222") as opened:
        assert (opened.path.read_text(), opened.name, opened.media_type) == ("content", "a_b.txt", "text/plain")
    assert {folder.key: folder.parent for folder in content.folders()} == {"ABOVE": None, "BELOW": "ABOVE"}
    assert [entity.pid for entity in content.entities()] == [ORCID]
    assert len(content.changes(0).items) == 4

    with pytest.raises(Conflict):
        fill(app, [])


@pytest.mark.parametrize(
    ("items", "message"),
    [
        ([original("BOOK"), original("BOOK")], "occurs twice"),
        ([original("BOOK", "novel")], r"BOOK \(BOOK\): There is no type"),
        ([original("BOOK", fields={"title": "One", "colour": "red"})], "no field 'colour'"),
        ([original("BOOK", folders=["NOWHERE"])], "no such folder"),
        ([original("NOTE", "note", parent="BOOK", fields={"note": "Text"})], "could belong to"),
        ([OriginalItem(original("BOOK").content, "yesterday", MODIFIED)], "dates are wrong"),
        ([OriginalItem(original("BOOK").content, "0001-01-01T00:00:00+10:00", MODIFIED)], "dates are wrong"),
    ],
)
def test_all_or_nothing(app: RunningApp, items: list[OriginalItem], message: str) -> None:
    with pytest.raises(InvalidRequest, match=message):
        fill(app, [original("FIRST"), *items])
    content = app.core.services.one(LibraryStore).open("new", None)
    assert content.find(ItemQuery()).total == 0 and not content.folders() and not content.changes(0).version


@pytest.mark.parametrize(
    "folders",
    [
        [Folder(key="A", version=0, name="A", parent="B"), Folder(key="B", version=0, name="B", parent="A")],
        [Folder(key="A", version=0, name="A", parent="MISSING")],
        [Folder(key="A", version=0, name="A"), Folder(key="A", version=0, name="B")],
        [Folder(key="A", version=0, name=" ")],
    ],
)
def test_wrong_folders(app: RunningApp, folders: list[Folder]) -> None:
    with pytest.raises(InvalidRequest):
        fill(app, [], folders)


def test_no_file_is_left_after_a_failure(app: RunningApp, tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.write_text("content")

    @contextmanager
    def opener() -> Iterator[ItemFile]:
        yield ItemFile(source, "a.txt", "text/plain")

    files = app.core.settings.data_dir / "plugins" / "references" / "files"
    with pytest.raises(InvalidRequest, match="could belong to"):
        fill(
            app,
            [
                original("BOOK"),
                attachment("FILE2222", opener),
                original("NOTE", "note", parent="NOWHERE", fields={"note": "Text"}),
            ],
        )
    assert not [path for path in files.rglob("*") if path.is_file()]
    fill(app, [original("BOOK"), attachment("FILE2222", opener)])
    assert [path.name for path in files.rglob("*") if path.is_file()] == ["a.txt"]


def test_libraries_of_other_systems(start_app: StartApp) -> None:
    root = Path(__file__).parents[3]
    app = start_app("simulated_remote", plugin_dirs=(root / "plugins", root / "tests" / "plugins"))
    app.core.libraries.add("new", "New", kind="remote")
    with pytest.raises(InvalidRequest, match="another system"):
        fill(app, [])
