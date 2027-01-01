"""The synchronization, against a server that follows the rules of Zotero's."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from zotero_replica import (
    AccessDenied,
    Cancelled,
    Data,
    Kind,
    LibraryId,
    Limit,
    ObjectChanged,
    Progress,
    Remote,
    Replica,
    Rules,
    Side,
    Stored,
    Synchronizer,
    Unavailable,
    libraries_of_key,
)
from zotero_replica.testing import FakeLibrary, FakeZotero


@pytest.fixture
def zotero() -> Iterator[FakeZotero]:
    with FakeZotero() as server:
        yield server


class App:
    """A replica with access to the server, like one installation of Zotero."""

    def __init__(self, zotero: FakeZotero, path: Path, rules: Rules | None = None):
        self.zotero = zotero
        self.replica = Replica(path, rules)
        self.remote = Remote(LibraryId("user", 1), zotero.key, endpoint=zotero.endpoint)
        self.reports: list[Progress] = []
        self.cancelled = False

    def sync(self) -> None:
        """Synchronize without waiting between attempts."""
        Synchronizer(
            self.replica,
            self.remote,
            report=self.reports.append,
            is_cancelled=lambda: self.cancelled,
            sleep=lambda seconds: None,
        ).run()

    def item(self, key: str) -> Stored:
        stored = self.replica.get(Kind.ITEM, key)
        assert stored
        return stored

    def change(self, key: str, changes: Data, kind: Kind = Kind.ITEM) -> None:
        stored = self.replica.get(kind, key)
        assert stored
        self.replica.put(kind, {**stored.data, **changes}, stored.sequence)

    def titles(self) -> set[object]:
        return {stored.data.get("title") for stored in self.replica.all(Kind.ITEM)}


@pytest.fixture
def app(zotero: FakeZotero, tmp_path: Path) -> App:
    return App(zotero, tmp_path / "one.db")


def book(title: str, **more: str | list[str]) -> Data:
    return {"itemType": "book", "title": title, "tags": [], "collections": [], "relations": {}, **more}  # type: ignore[dict-item]


def same(app: App, library: FakeLibrary) -> None:
    """The replica and the server have the same content."""
    for kind, name in ((Kind.ITEM, "items"), (Kind.COLLECTION, "collections")):
        stored = {each.key: {**each.data, "version": each.version} for each in app.replica.all(kind)}
        assert stored == library.objects[name]
    pending = app.replica.pending()
    assert (pending.objects, pending.conflicts, pending.problems) == (0, 0, ())


def test_download(app: App, zotero: FakeZotero) -> None:
    library = zotero.library
    folder = library.put("collections", {"name": "Folder", "parentCollection": False})
    first = library.put("items", {**book("First"), "collections": [folder], "tags": [{"tag": "auto", "type": 1}]})
    library.put("items", {"itemType": "note", "note": "<p>Text</p>", "parentItem": first})
    library.put("items", {**book("Thrown away"), "deleted": 1})
    library.put("searches", {"name": "Search", "conditions": []})
    library.settings["tagColors"] = {"value": [{"name": "auto", "color": "#990000"}], "version": 1}
    app.sync()
    same(app, library)
    assert len(app.replica.all(Kind.SEARCH)) == 1
    assert app.replica.setting("tagColors") == library.settings["tagColors"]

    library.change(first, {"title": "Changed"})
    library.delete("collections", folder)
    app.sync()
    same(app, library)

    # Nothing new: only a few requests
    zotero.requests.clear()
    app.sync()
    assert len(zotero.requests) == 5


def test_many_objects_and_an_interruption(app: App, zotero: FakeZotero) -> None:
    for number in range(120):
        zotero.library.put("items", book(f"Book {number}"))

    def stop(method: str, path: str) -> None:
        app.cancelled = len(app.replica.all(Kind.ITEM)) >= 50

    zotero.before = stop
    with pytest.raises(Cancelled):
        app.sync()
    zotero.before = lambda method, path: None
    app.cancelled = False
    kept = len(app.replica.all(Kind.ITEM))
    assert 50 <= kept < 120
    gone = app.replica.all(Kind.ITEM)[0].key
    zotero.library.delete("items", gone)

    app.reports.clear()
    app.sync()
    same(app, zotero.library)
    assert max(report.total for report in app.reports) == 120 - kept, "What is there already is not fetched again"


def test_upload(app: App, zotero: FakeZotero) -> None:
    app.sync()
    folder = app.replica.put(Kind.COLLECTION, {"name": "Folder", "parentCollection": False}).key
    below = app.replica.put(Kind.COLLECTION, {"name": "Below", "parentCollection": folder}).key
    item = app.replica.put(Kind.ITEM, {**book("Mine"), "collections": [below], "place": "Berlin"}).key
    note = app.replica.put(Kind.ITEM, {"itemType": "note", "note": "Text", "parentItem": item}).key
    assert app.replica.pending().objects == 4
    app.sync()
    same(app, zotero.library)
    assert zotero.library.objects["items"][note]["parentItem"] == item

    # Only what has changed is sent, and what was removed is emptied
    data = {name: value for name, value in app.item(item).data.items() if name != "place"}
    app.replica.put(Kind.ITEM, {**data, "title": "Changed"})
    zotero.library.objects["items"][item]["unknownHere"] = "stays"
    app.sync()
    after = zotero.library.objects["items"][item]
    assert (after["title"], after["place"], after["unknownHere"]) == ("Changed", "", "stays")

    app.replica.delete(Kind.ITEM, item)
    app.replica.delete(Kind.COLLECTION, folder)
    app.sync()
    same(app, zotero.library)
    assert not zotero.library.objects["items"] and not zotero.library.objects["collections"]


def test_many_uploads(app: App, zotero: FakeZotero) -> None:
    with app.replica.writing() as writer:
        for number in range(120):
            writer.put(Kind.ITEM, book(f"Book {number}"))
    app.sync()
    same(app, zotero.library)
    app.sync()
    assert zotero.library.version == 120


def test_changes_of_both_sides_are_combined(app: App, zotero: FakeZotero) -> None:
    library = zotero.library
    key = library.put(
        "items", {**book("Title"), "place": "Bonn", "tags": [{"tag": "a", "type": 1}, {"tag": "b"}, {"tag": "c"}]}
    )
    app.sync()
    app.change(key, {"title": "Mine", "tags": [{"tag": "a", "type": 1}, {"tag": "b"}, {"tag": "new"}]})
    library.change(key, {"place": "Köln", "tags": [{"tag": "a", "type": 1}, {"tag": "c"}, {"tag": "other"}]})
    app.sync()
    same(app, library)
    after = library.objects["items"][key]
    assert (after["title"], after["place"]) == ("Mine", "Köln")
    assert after["tags"] == [{"tag": "a", "type": 1}, {"tag": "other"}, {"tag": "new"}]


@pytest.mark.parametrize("keep", list(Side))
def test_conflict(app: App, zotero: FakeZotero, keep: Side) -> None:
    library = zotero.library
    key = library.put("items", {**book("Title"), "place": "Bonn"})
    app.sync()
    app.change(key, {"title": "Mine", "place": "Köln"})
    library.change(key, {"title": "Theirs"})
    app.sync()
    [conflict] = app.replica.conflicts()
    assert conflict.fields == ("title",) and conflict.remote
    assert (conflict.local["title"], conflict.remote["title"]) == ("Mine", "Theirs")
    # Until somebody decides, both keep theirs, and the rest goes on
    app.replica.put(Kind.ITEM, book("Another"))
    app.sync()
    assert app.item(key).data["title"] == "Mine"
    assert {item["title"] for item in library.objects["items"].values()} == {"Theirs", "Another"}

    app.replica.resolve(Kind.ITEM, key, keep)
    app.sync()
    same(app, library)
    after = library.objects["items"][key]
    assert (after["title"], after["place"]) == (("Mine", "Köln") if keep is Side.LOCAL else ("Theirs", "Bonn"))


@pytest.mark.parametrize("keep", list(Side))
def test_deleted_there_and_changed_here(app: App, zotero: FakeZotero, keep: Side) -> None:
    library = zotero.library
    key = library.put("items", book("Title"))
    note = library.put("items", {"itemType": "note", "note": "Text", "parentItem": key})
    other = library.put("items", {"itemType": "note", "note": "Other", "parentItem": key})
    app.sync()
    app.change(note, {"note": "Mine"})
    library.delete("items", key)
    app.sync()
    [conflict] = app.replica.conflicts()
    assert (conflict.key, conflict.remote) == (key, None)
    app.sync()
    assert not library.objects["items"]

    app.replica.resolve(Kind.ITEM, key, keep)
    app.sync()
    same(app, library)
    assert library.objects["items"].keys() == ({key, note, other} if keep is Side.LOCAL else set())


def test_changed_there_and_deleted_here(app: App, zotero: FakeZotero) -> None:
    key = zotero.library.put("items", book("Title"))
    app.sync()
    app.replica.delete(Kind.ITEM, key)
    zotero.library.change(key, {"title": "Still needed"})
    app.sync()
    same(app, zotero.library)
    assert app.titles() == {"Still needed"}


def test_deleted_on_both_sides(app: App, zotero: FakeZotero) -> None:
    key = zotero.library.put("items", book("Title"))
    app.sync()
    app.replica.delete(Kind.ITEM, key)
    zotero.library.delete("items", key)
    app.sync()
    same(app, zotero.library)


def test_folders_never_need_a_decision(app: App, zotero: FakeZotero) -> None:
    library = zotero.library
    renamed, gone = (library.put("collections", {"name": name, "parentCollection": False}) for name in ("One", "Two"))
    app.sync()
    app.change(renamed, {"name": "Mine"}, Kind.COLLECTION)
    app.change(gone, {"name": "Needed"}, Kind.COLLECTION)
    library.change(renamed, {"name": "Theirs"}, "collections")
    library.delete("collections", gone)
    app.sync()
    app.sync()
    same(app, library)
    assert {each["name"] for each in library.objects["collections"].values()} == {"Theirs", "Needed"}


@pytest.mark.parametrize("deleted_there", [False, True])
def test_a_deleted_folder_does_not_come_back_with_an_item(app: App, zotero: FakeZotero, deleted_there: bool) -> None:
    library = zotero.library
    folder = library.put("collections", {"name": "Folder", "parentCollection": False})
    key = library.put("items", {**book("Book"), "collections": [folder]})
    app.sync()
    app.replica.delete(Kind.COLLECTION, folder)
    library.change(key, {"title": "Changed in Zotero"})

    def delete(method: str, path: str) -> None:
        # After the item was fetched with the folder
        if deleted_there and method == "GET" and path.endswith("/deleted") and folder in library.objects["collections"]:
            library.delete("collections", folder)

    zotero.before = delete
    app.sync()
    app.sync()
    same(app, library)
    assert app.item(key).data["collections"] == []


def test_somebody_writes_at_the_same_time(app: App, zotero: FakeZotero) -> None:
    library = zotero.library
    library.put("items", book("First"))
    left = 3

    def interfere(method: str, path: str) -> None:
        nonlocal left
        if left and method == "GET" and path.endswith("/items"):
            left -= 1
            library.put("items", book(f"In between {left}"))

    zotero.before = interfere
    app.replica.put(Kind.ITEM, book("Mine"))
    app.sync()
    same(app, library)
    assert len(library.objects["items"]) == 5


def test_somebody_writes_all_the_time(app: App, zotero: FakeZotero) -> None:
    def interfere(method: str, path: str) -> None:
        zotero.library.put("items", book("Again"))

    zotero.before = interfere
    with pytest.raises(Unavailable):
        app.sync()


def test_changed_while_it_is_uploaded(app: App, zotero: FakeZotero) -> None:
    app.sync()
    key = app.replica.put(Kind.ITEM, book("First")).key
    gone = app.replica.put(Kind.ITEM, book("Gone")).key

    def edit(method: str, path: str) -> None:
        if method == "POST":
            zotero.before = lambda method, path: None
            app.change(key, {"title": "Second"})
            app.replica.delete(Kind.ITEM, gone)

    zotero.before = edit
    app.sync()
    assert app.item(key).data["title"] == "Second"
    app.sync()
    same(app, zotero.library)
    assert app.titles() == {"Second"}


def test_refused_objects_do_not_stop_the_others(app: App, zotero: FakeZotero) -> None:
    app.sync()
    bad = app.replica.put(Kind.ITEM, book("refuse this")).key
    app.replica.put(Kind.ITEM, book("Good"))
    app.sync()
    assert len(zotero.library.objects["items"]) == 1
    assert app.replica.pending().problems == ("Not this title",)
    app.change(bad, {"title": "Better"})
    app.sync()
    same(app, zotero.library)


def test_change_of_the_type(app: App, zotero: FakeZotero) -> None:
    key = zotero.library.put("items", {**book("Title"), "numPages": "10"})
    app.sync()
    data = {name: value for name, value in app.item(key).data.items() if name != "numPages"}
    app.replica.put(Kind.ITEM, {**data, "itemType": "report", "institution": "Institute"})
    app.sync()
    app.sync()
    after = zotero.library.objects["items"][key]
    assert (after["itemType"], after["institution"], after["numPages"]) == ("report", "Institute", "")
    assert app.replica.pending().objects == 0


def test_only_reading(app: App, zotero: FakeZotero) -> None:
    zotero.can_write = False
    zotero.library.put("items", book("Theirs"))
    app.replica.put(Kind.ITEM, book("Mine"))
    access = app.remote.access()
    assert access.can_read and not access.can_write
    Synchronizer(app.replica, app.remote, can_write=access.can_write).run()
    assert app.titles() == {"Theirs", "Mine"}
    assert app.replica.pending().objects == 1


def test_why_a_library_is_read_only() -> None:
    with FakeZotero("groups/7", "users/1", "users/2") as zotero:

        def limit(path: str, key: str = zotero.key) -> Limit | None:
            access = Remote(LibraryId.parse(path), key, endpoint=zotero.endpoint).access()
            assert access.can_write == (access.limit is None)
            return access.limit

        assert limit("groups/7") is limit("users/1") is None
        zotero.public = True
        assert limit("groups/7", "") is Limit.NO_KEY
        zotero.public = False
        assert limit("users/2") is Limit.OTHER_USER
        zotero.group = {**zotero.group, "owner": 5, "members": [1]}
        assert limit("groups/7") is None
        zotero.group = {**zotero.group, "libraryEditing": "admins"}
        assert limit("groups/7") is Limit.ROLE
        zotero.group = {**zotero.group, "admins": [1]}
        assert limit("groups/7") is None
        zotero.can_write = False
        assert limit("groups/7") is limit("users/1") is Limit.KEY


def test_wrong_key_and_problems_of_the_server(app: App, zotero: FakeZotero) -> None:
    zotero.library.put("items", book("Title"))
    zotero.failures = [503]
    app.sync()  # Reading is tried again
    same(app, zotero.library)
    with pytest.raises(AccessDenied) as error:
        Remote(LibraryId("user", 1), "wrong-key", endpoint=zotero.endpoint).access()
    assert "wrong-key" not in str(error.value)
    assert not Remote(LibraryId("user", 2), zotero.key, endpoint=zotero.endpoint).library.path.endswith("1")


def test_changes_for_the_application(app: App, zotero: FakeZotero) -> None:
    library = zotero.library
    folder = library.put("collections", {"name": "Folder", "parentCollection": False})
    item = library.put("items", {**book("Title"), "collections": [folder]})
    app.sync()
    changes = app.replica.changes(0)
    assert [each.key for each in changes.changed[Kind.ITEM]] == [item]
    assert not any(app.replica.changes(changes.sequence).changed.values())

    # The items of a folder in the trash look different, so they are reported too
    library.change(folder, {"deleted": True}, "collections")
    app.sync()
    after = app.replica.changes(changes.sequence)
    assert [each.key for each in after.changed[Kind.ITEM]] == [item]
    library.delete("items", item)
    app.sync()
    assert app.replica.changes(after.sequence).deleted[Kind.ITEM] == [item]


def test_an_item_without_its_parent_waits(app: App) -> None:
    child: Data = {"key": "CHILD234", "version": 1, "itemType": "note", "note": "", "parentItem": "PARENT23"}
    with app.replica.writing() as writer:
        writer.apply(Kind.ITEM, [child])
    first = app.replica.changes(0)
    assert not first.changed[Kind.ITEM]
    with app.replica.writing() as writer:
        writer.apply(Kind.ITEM, [{"key": "PARENT23", "version": 2, "itemType": "book"}])
    assert {each.key for each in app.replica.changes(first.sequence).changed[Kind.ITEM]} == {"CHILD234", "PARENT23"}


def test_a_change_states_what_it_is_based_on(app: App) -> None:
    first = app.replica.put(Kind.ITEM, book("Title"), 0)
    second = app.replica.put(Kind.ITEM, {**first.data, "title": "New"}, first.sequence)
    assert app.replica.put(Kind.ITEM, second.data, second.sequence) == second, "Nothing has changed"
    for call in (
        lambda: app.replica.put(Kind.ITEM, {**first.data, "title": "Late"}, first.sequence),
        lambda: app.replica.delete(Kind.ITEM, first.key, first.sequence),
    ):
        with pytest.raises(ObjectChanged):
            call()


def test_two_replicas(app: App, zotero: FakeZotero, tmp_path: Path) -> None:
    """Changes in random order end with the same content everywhere."""
    import random

    other = App(zotero, tmp_path / "two.db")
    chance = random.Random(4)
    for step in range(150):
        each = chance.choice((app, other))
        items = each.replica.all(Kind.ITEM)
        folders = each.replica.all(Kind.COLLECTION)
        action = chance.randrange(8)
        if action == 0 or not items or not folders:
            each.replica.put(Kind.ITEM, book(f"Book {step}"))
            each.replica.put(Kind.COLLECTION, {"name": f"Folder {step}", "parentCollection": False})
        elif action == 1:
            each.change(chance.choice(items).key, {"title": f"Changed {step}"})
        elif action == 2:
            each.change(chance.choice(items).key, {"collections": [chance.choice(folders).key]})
        elif action == 3 and step % 3 == 0:
            each.replica.delete(Kind.ITEM, chance.choice(items).key)
        elif action == 4 and step % 3 == 0:
            each.replica.delete(Kind.COLLECTION, chance.choice(folders).key)
        elif action == 5:
            each.change(chance.choice(items).key, {"tags": [{"tag": f"tag {step % 5}"}]})
        else:
            each.sync()
    for _ in range(3):
        for each in (app, other):
            each.sync()
            for conflict in each.replica.conflicts():
                each.replica.resolve(conflict.kind, conflict.key, Side.LOCAL)
            each.sync()
    same(app, zotero.library)
    same(other, zotero.library)
    assert len(zotero.library.objects["items"]) > 5


@pytest.mark.parametrize(
    ("text", "path"),
    [
        ("groups/12", "groups/12"),
        (" user:7 ", "users/7"),
        ("https://www.zotero.org/groups/12/some-name/library", "groups/12"),
    ],
)
def test_names_of_libraries(text: str, path: str) -> None:
    assert LibraryId.parse(text).path == path


@pytest.mark.parametrize("text", ["", "12", "groups/name", "https://www.zotero.org/ann/library"])
def test_wrong_names_of_libraries(text: str) -> None:
    with pytest.raises(ValueError):
        LibraryId.parse(text)


def test_notes_that_belong_to_the_application(zotero: FakeZotero, tmp_path: Path) -> None:
    def is_part(data: Data) -> bool:
        return data.get("itemType") == "note" and str(data.get("note")).startswith("part")

    def combine(name: str, base: Data, local: Data, remote: Data) -> str | None:
        return f"{remote['note']}+{local['note']}" if name == "note" and is_part(local) else None

    app = App(zotero, tmp_path / "rules.db", Rules(is_part, combine))
    library = zotero.library
    item = library.put("items", book("Title"))
    keys = {
        text: library.put("items", {"itemType": "note", "note": text, "parentItem": item, "tags": []})
        for text in ("part", "other")
    }
    app.sync()
    assert [each.key for each in app.replica.children_of([item, "ABCD2345"], "part")[item]] == [keys["part"]]

    before = app.item(item).sequence
    library.change(keys["other"], {"note": "changed"})
    app.sync()
    assert app.item(item).sequence == before
    app.change(keys["part"], {"note": "part here"})
    assert app.item(item).sequence > before, "The item counts as changed too"
    assert app.item(item).synced, "But there is nothing to upload"

    library.change(keys["part"], {"note": "part there"})
    app.change(keys["other"], {"note": "here"})
    library.change(keys["other"], {"note": "there"})
    app.sync()
    assert library.objects["items"][keys["part"]]["note"] == "part there+part here"
    assert [conflict.key for conflict in app.replica.conflicts()] == [keys["other"]]

    before = app.item(item).sequence
    library.delete("items", keys["part"])
    app.sync()
    assert app.item(item).sequence > before
    before = app.item(item).sequence
    with app.replica.writing() as writer:
        writer.touch(Kind.ITEM)
    assert app.item(item).sequence > before


def test_libraries_of_a_key() -> None:
    with FakeZotero("groups/7", "users/1", "groups/8", "groups/9", "groups/10") as zotero:
        zotero.libraries["users/1"].put("items", {"itemType": "book", "title": "One"})
        zotero.groups = {
            "groups/7": {"name": "zebra"},
            "groups/8": {"name": "Open", "type": "PublicOpen", "libraryReading": "all"},
            "groups/9": {"name": "Hidden"},
            "groups/10": {"name": "For administrators", "owner": 2, "libraryEditing": "admins"},
        }

        def found() -> list[tuple[str, str, bool, int | None, bool]]:
            reached = libraries_of_key(zotero.key, endpoint=zotero.endpoint)
            assert reached.username == "ann"
            return [
                (each.library.path, each.name, each.is_public, each.items, each.can_write) for each in reached.libraries
            ]

        everything: Data = {"library": True, "write": True}
        zotero.group_rights = {"7": everything, "10": dict(everything)}
        assert found() == [
            ("users/1", "ann", False, 1, True),
            ("groups/10", "For administrators", False, 0, False),
            ("groups/8", "Open", True, 0, False),
            ("groups/7", "zebra", False, 0, True),
        ]

        zotero.group_rights = None
        zotero.can_write = False
        assert [each[4] for each in found()] == [False] * 5

        with pytest.raises(AccessDenied):
            libraries_of_key("wrong-key", endpoint=zotero.endpoint)


def test_more_groups_than_zotero_sends_at_once() -> None:
    with FakeZotero("users/1", *(f"groups/{number}" for number in range(1, 151))) as zotero:
        assert len(libraries_of_key(zotero.key, endpoint=zotero.endpoint).libraries) == 151
