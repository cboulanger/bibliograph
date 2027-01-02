"""Who has created and changed items in Zotero."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from zotero_replica import Author, Authorship, Kind, LibraryId, Remote, Replica, Synchronizer
from zotero_replica.testing import FakeZotero

ANN = Author(1, "ann", "https://www.zotero.org/ann")
BEN = Author(2, "Ben Two", "https://www.zotero.org/ben_two")
OLD = "2020-01-01T00:00:00Z"
NEW = "2021-01-01T00:00:00Z"


@pytest.fixture
def zotero() -> Iterator[FakeZotero]:
    with FakeZotero("groups/7") as server:
        yield server


def sync(zotero: FakeZotero, replica: Replica, library: str = "groups/7") -> None:
    remote = Remote(LibraryId.parse(library), zotero.key, endpoint=zotero.endpoint)
    Synchronizer(replica, remote, sleep=lambda seconds: None).run()


def test_people_of_a_group(zotero: FakeZotero, tmp_path: Path) -> None:
    replica, library = Replica(tmp_path / "one.db"), zotero.library
    key = library.put("items", {"itemType": "book", "title": "One", "dateModified": OLD})
    other = library.put("items", {"itemType": "book", "title": "Two", "dateModified": OLD})
    library.author = (2, "Ben Two")
    library.change(other, {"title": "Two b"})
    sync(zotero, replica)
    # Nobody knows when the last editor has changed it, only when somebody has
    assert replica.authorships([key, other, "MISSING2"]) == {key: Authorship(ANN), other: Authorship(ANN, BEN)}

    library.change(key, {"title": "One b", "dateModified": NEW})
    sync(zotero, replica)
    assert replica.authorships([key]) == {key: Authorship(ANN, BEN, NEW)}
    # Zotero does not name the editor if it is the creator, and does not change the time for folders
    library.author = (1, "ann")
    library.change(key, {"collections": []})
    sync(zotero, replica)
    found = replica.authorships([key])[key]
    assert (found.creator, found.editor) == (ANN, ANN)
    assert found.edited > NEW

    library.delete("items", key)
    sync(zotero, replica)
    assert replica.authorships([key]) == {}


def test_library_of_a_user(tmp_path: Path) -> None:
    with FakeZotero() as zotero:
        replica = Replica(tmp_path / "one.db")
        key = zotero.library.put("items", {"itemType": "book", "title": "One"})
        sync(zotero, replica, "users/1")
        assert replica.authorships([key]) == {key: Authorship(ANN)}


def test_uploads_name_nobody(zotero: FakeZotero, tmp_path: Path) -> None:
    """Zotero only knows the owner of the key."""
    replica = Replica(tmp_path / "one.db")
    sync(zotero, replica)
    key = replica.put(Kind.ITEM, {"itemType": "book", "title": "One"}).key
    sync(zotero, replica)
    assert replica.authorships([key]) == {key: Authorship()}
    zotero.library.author = (2, "Ben Two")
    zotero.library.change(key, {"title": "Two", "dateModified": NEW})
    sync(zotero, replica)
    assert replica.authorships([key]) == {key: Authorship(None, BEN, NEW)}


def test_replica_from_before(zotero: FakeZotero, tmp_path: Path) -> None:
    """The items are fetched once more. Changes that were not uploaded stay."""
    path = tmp_path / "one.db"
    replica = Replica(path)
    key, other = (zotero.library.put("items", {"itemType": "book", "title": title}) for title in ("One", "Two"))
    sync(zotero, replica)
    with sqlite3.connect(path) as connection:
        connection.executescript("DROP TABLE authors; DROP TABLE authorships; PRAGMA user_version = 1;")

    replica = Replica(path)
    stored = replica.get(Kind.ITEM, key)
    assert stored
    replica.put(Kind.ITEM, {**stored.data, "title": "Changed"}, stored.sequence)
    since = replica.changes(0).sequence
    sync(zotero, replica)
    assert replica.authorships([key, other]) == {key: Authorship(ANN), other: Authorship(ANN)}
    assert zotero.library.objects["items"][key]["title"] == "Changed"
    assert {item.key for item in replica.changes(since).changed[Kind.ITEM]} == {key, other}

    zotero.requests.clear()
    sync(zotero, replica)
    assert len(zotero.requests) == 5, "Nothing is fetched again"
