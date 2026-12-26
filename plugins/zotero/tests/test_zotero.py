"""Libraries in Zotero. The other side is a server in memory that follows the rules of the real one."""

import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.plugin_api import ItemAddresses
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient
from zotero_replica.testing import FakeLibrary, FakeZotero

from conftest import StartApp

KEY = "a-key-for-tests"
ITEMS = "/api/v1/plugins/references/libraries/books"
FOLDERS = "/api/v1/plugins/folders/libraries/books/folders"
ZOTERO = "/api/v1/plugins/zotero/libraries/books"
ADMIN = "/api/v1/plugins/access_admin"
SETTINGS = f"{ADMIN}/library-settings/books/zotero"

Json = dict[str, Any]


@dataclass
class Setup:
    """A library in Zotero, and somebody who edits it in Bibliograph."""

    app: RunningApp
    zotero: FakeZotero
    admin: TestClient
    ann: TestClient
    mode: str
    settings: Json = field(default_factory=dict)

    @property
    def library(self) -> FakeLibrary:
        return self.zotero.library

    def configure(self, **values: Any) -> None:
        response = self.admin.put(SETTINGS, json=values)
        assert response.status_code == 204, response.text

    def status(self) -> Json:
        response = self.ann.get(f"{ZOTERO}/status")
        assert response.status_code == 200, response.text
        status: Json = response.json()
        return status

    def sync(self) -> None:
        """Wait for a complete synchronization that starts now."""
        if self.mode != "copy":
            return
        before = time.time()
        self.ann.post(f"{ZOTERO}/synchronize")
        wait_until(lambda: self.status()["error"] or (self.status()["synchronized"] or 0) > before)
        wait_until(lambda: self.status()["phase"] is None)
        self.app.settle()

    def save(self, **change: Any) -> Json:
        response = self.ann.post(f"{ITEMS}/items", json=[change])
        assert response.status_code == 200, response.text
        result: Json = response.json()[0]
        return result

    def item(self, key: str) -> Json:
        response = self.ann.get(f"{ITEMS}/items/{key}")
        assert response.status_code == 200, response.text
        item: Json = response.json()
        return item

    def titles(self, **query: Any) -> list[str]:
        response = self.ann.get(f"{ITEMS}/items", params=query)
        assert response.status_code == 200, response.text
        return [item["title"] for item in response.json()["items"]]


def wait_until(check: Callable[[], object], seconds: float = 15) -> None:
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "It takes too long"
        time.sleep(0.02)


@pytest.fixture
def zotero() -> Iterator[FakeZotero]:
    with FakeZotero("groups/7", key=KEY) as server:
        yield server


@pytest.fixture
def app(start_app: StartApp, zotero: FakeZotero) -> RunningApp:
    """An application with an empty library of the kind `zotero`, which has no settings yet."""
    app = start_app("access_admin", "folders", "search", "zotero", "trash")
    admin = app.login("admin")
    response = admin.put(f"{ADMIN}/plugin-settings/zotero", json={"endpoint": zotero.endpoint})
    assert response.status_code == 204, response.text
    app.core.libraries.add("books", "Books", "zotero")
    app.core.access.set_library(app.core.access.add_project("books").id, "books")
    return app


def make_setup(app: RunningApp, zotero: FakeZotero, mode: str) -> Setup:
    setup = Setup(app, zotero, app.login("admin"), app.add_user("ann", "books", Right.EDIT), mode)
    setup.configure(address="https://www.zotero.org/groups/7/some-name", api_key=KEY, mode=mode)
    return setup


@pytest.fixture(params=["copy", "direct"])
def setup(request: pytest.FixtureRequest, app: RunningApp, zotero: FakeZotero) -> Setup:
    return make_setup(app, zotero, request.param)


@pytest.fixture
def copy(app: RunningApp, zotero: FakeZotero) -> Setup:
    return make_setup(app, zotero, "copy")


@pytest.fixture
def direct(app: RunningApp, zotero: FakeZotero) -> Setup:
    return make_setup(app, zotero, "direct")


def book(title: str, **more: Any) -> Json:
    return {"itemType": "book", "title": title, **more}


# Both modes


def test_read(setup: Setup) -> None:
    library = setup.library
    folder = library.put("collections", {"name": "Folder", "parentCollection": False})
    library.put("collections", {"name": "Below", "parentCollection": folder})
    ann = {"creatorType": "author", "firstName": "Ann", "lastName": "Smith"}
    key = library.put("items", book("Second", creators=[ann], collections=[folder], date="May 1999"))
    library.put("items", book("First", creators=[{"creatorType": "author", "name": "Institute"}]))
    library.put("items", {"itemType": "note", "note": "<p>Text</p>", "parentItem": key})
    library.put("items", book("Gone", deleted=1))
    setup.sync()

    item = setup.item(key)
    assert item["fields"] == {"title": "Second", "date": "May 1999"}
    assert item["creators"] == [{"role": "author", "family": "Smith", "given": "Ann", "pids": [], "name": "Smith, Ann"}]
    assert item["folders"] == [folder]
    assert setup.titles() == ["First", "Second"]
    assert setup.titles(sort="title", descending=True) == ["Second", "First"]
    assert setup.titles(folder=folder) == ["Second"]
    assert setup.titles(trashed=True) == ["Gone"]
    assert setup.titles(search="seco") == ["Second"]
    assert setup.titles(search="type:book first") == ["First"]
    children = setup.ann.get(f"{ITEMS}/items/{key}/children").json()
    assert [child["fields"] for child in children] == [{"note": "<p>Text</p>"}]
    folders = setup.ann.get(FOLDERS).json()
    assert {each["name"] for each in folders} == {"Folder", "Below"}


def test_write(setup: Setup) -> None:
    setup.sync()
    created = setup.ann.post(FOLDERS, json=[{"name": "Folder"}]).json()[0]
    assert created["status"] == "saved", created
    author = {"role": "author", "family": "Smith", "given": "Ann"}
    result = setup.save(
        type="book", fields={"title": "Mine"}, creators=[author], tags=["one"], folders=[created["key"]]
    )
    assert result["status"] == "saved", result
    key, version = result["key"], result["current"]["version"]
    note = setup.save(type="note", parent=key, fields={"note": "<p>Text</p>"})
    assert note["status"] == "saved", note
    setup.sync()
    stored = setup.library.objects["items"][key]
    assert (stored["title"], stored["tags"], stored["collections"]) == ("Mine", [{"tag": "one"}], [created["key"]])
    assert stored["creators"] == [{"creatorType": "author", "firstName": "Ann", "lastName": "Smith"}]
    assert setup.library.objects["items"][note["key"]]["parentItem"] == key

    version = setup.item(key)["version"]
    assert setup.save(key=key, version=version, trashed=True)["status"] == "saved"
    assert setup.save(key=key, version=version, fields={"title": "Late"})["status"] == "conflict"
    setup.sync()
    assert setup.library.objects["items"][key]["deleted"]

    version = setup.item(key)["version"]
    [result] = setup.ann.post(f"{ITEMS}/deleted-items", json={key: version}).json()
    assert result["status"] == "saved", result
    setup.sync()
    assert not setup.library.objects["items"]


def test_addresses_in_a_knowledge_graph(setup: Setup) -> None:
    key = setup.library.put("items", book("Title"))
    setup.sync()
    [(_, addresses)] = setup.app.core.services.all(ItemAddresses)
    assert f"{addresses.prefix('books')}{key}" == f"http://zotero.org/groups/7/items/{key}"
    setup.app.core.libraries.add("own", "Own")
    setup.app.core.libraries.add("unfinished", "Unfinished", "zotero")
    assert [addresses.prefix(library) for library in ("own", "unfinished", "missing")] == [None] * 3


def test_what_bibliograph_does_not_know_stays(setup: Setup) -> None:
    library = setup.library
    trashed = library.put("collections", {"name": "Trashed", "parentCollection": False, "deleted": True})
    folder = library.put("collections", {"name": "Folder", "parentCollection": False})
    key = library.put(
        "items",
        book(
            "Title",
            tags=[{"tag": "automatic", "type": 1}, {"tag": "other"}],
            relations={"dc:relation": "http://zotero.org/groups/7/items/ABCD2345"},
            collections=[trashed],
            inPublications=False,
            fieldOfTheFuture="x",
        ),
    )
    setup.sync()
    item = setup.item(key)
    assert item["folders"] == ([] if setup.mode == "copy" else [trashed])
    assert (
        setup.save(key=key, version=item["version"], tags=["automatic", "new"], folders=[folder])["status"] == "saved"
    )
    setup.sync()
    after = library.objects["items"][key]
    assert after["tags"] == [{"tag": "automatic", "type": 1}, {"tag": "new"}]
    assert set(after["collections"]) == {trashed, folder}  # type: ignore[arg-type]
    assert after["relations"] and after["fieldOfTheFuture"] == "x"


def test_files(setup: Setup, tmp_path: Path) -> None:
    key = setup.library.put("items", book("Title"))
    theirs = setup.library.attach(b"%PDF theirs", "Ünï.pdf", key)
    page = setup.library.attach(b"<script>", "page.html", key, "text/html")
    setup.sync()
    assert setup.ann.get(ITEMS).json()["can_add_files"]
    response = setup.ann.get(f"{ITEMS}/items/{theirs}/file")
    assert (response.status_code, response.content) == (200, b"%PDF theirs")
    assert response.headers["content-disposition"] == "inline; filename*=UTF-8''%C3%9Cn%C3%AF.pdf"
    response = setup.ann.get(f"{ITEMS}/items/{page}/file")
    assert response.headers["content-disposition"].startswith("attachment"), "Pages could run scripts"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert setup.ann.get(f"{ITEMS}/items/{key}/file").status_code == 404

    response = setup.ann.post(
        f"{ITEMS}/items/{key}/files",
        params={"name": "../mine.txt"},
        content=b"mine",
        headers={"Content-Type": "text/plain"},
    )
    assert response.status_code == 200, response.text
    mine = response.json()["key"]
    assert setup.ann.get(f"{ITEMS}/items/{mine}/file").content == b"mine"
    children = setup.ann.get(f"{ITEMS}/items/{key}/children").json()
    assert {child["fields"]["filename"] for child in children} == {"Ünï.pdf", "page.html", "_mine.txt"}
    setup.sync()
    assert setup.library.files[mine] == b"mine"
    assert setup.library.objects["items"][mine]["parentItem"] == key
    for parent in ("MISSING2", "../../7"):
        response = setup.ann.post(f"{ITEMS}/items/{parent}/files", params={"name": "a"}, content=b"")
        assert response.status_code in (400, 404, 405), response.text


def test_only_reading(setup: Setup) -> None:
    setup.zotero.can_write = False
    setup.library.put("items", book("Title"))
    setup.configure(api_key=KEY)
    setup.sync()
    assert not setup.ann.get(ITEMS).json()["can_edit"]
    assert setup.ann.post(f"{ITEMS}/items", json=[{"type": "book"}]).status_code == 403
    message = setup.admin.post(f"{SETTINGS}/check").json()["message"]
    assert "'Group'" in message and "only be read" in message


def test_settings(setup: Setup) -> None:
    [shown] = setup.admin.get(f"{ADMIN}/library-settings").json()
    assert shown["stored"] == ["api_key"] and KEY not in str(shown)
    assert setup.ann.get(f"{ADMIN}/library-settings").status_code == 403
    assert KEY.encode() not in (setup.app.core.settings.data_dir / "app.db").read_bytes()
    message = setup.admin.post(f"{SETTINGS}/check").json()["message"]
    assert "read and changed" in message
    for wrong in (
        {"address": "somewhere"},
        {"mode": "other"},
        {"storage": "webdav", "mode": "copy"},
        {"storage": "s3", "mode": "copy"},
        {"path": "relative/path", "mode": "copy"},
        {"storage": "webdav", "webdav_url": "https://example.org", "webdav_shared": True, "mode": "copy"},
        {"unknown": 1},
        {"api_key": ""},
    ):
        response = setup.admin.put(SETTINGS, json=wrong)
        assert response.status_code in (400, 404), wrong
    setup.configure(api_key="wrong")
    response = setup.admin.post(f"{SETTINGS}/check")
    assert response.status_code == 403 and "wrong" in response.json()["message"], "The message, not the key"


def test_without_settings(app: RunningApp) -> None:
    ann = app.add_user("ann", "books", Right.EDIT)
    response = ann.get(ITEMS)
    assert response.status_code == 503 and "administrator" in response.json()["message"]
    assert app.login("admin").get(f"{ADMIN}/overview").json()["kinds"] == [
        {"id": "local", "label": ""},
        {"id": "zotero", "label": "Zotero"},
    ]


# Libraries with a copy


def test_the_copy_works_without_zotero(copy: Setup) -> None:
    copy.library.put("items", book("Title"))
    copy.sync()
    copy.zotero.failures = [500] * 100
    result = copy.save(type="book", fields={"title": "Written alone"})
    assert result["status"] == "saved"
    assert set(copy.titles()) == {"Title", "Written alone"}
    copy.sync()
    status = copy.status()
    assert status["error"] and status["pending"] == 1

    copy.zotero.failures = []
    copy.sync()
    status = copy.status()
    assert (status["error"], status["pending"]) == ("", 0)
    assert len(copy.library.objects["items"]) == 2


def test_changes_are_uploaded_without_a_request(copy: Setup) -> None:
    copy.sync()
    copy.save(type="book", fields={"title": "Title"})
    wait_until(lambda: copy.library.objects["items"])


def test_identifiers_stay_here(copy: Setup) -> None:
    author = {"creatorType": "author", "firstName": "Ann", "lastName": "Smith"}
    key = copy.library.put("items", book("Title", creators=[author]))
    copy.sync()
    pid = "https://orcid.org/0000-0002-1694-233X"
    creators = [{"role": "author", "family": "Smith", "given": "Ann", "pids": [pid]}]
    assert copy.save(key=key, version=copy.item(key)["version"], creators=creators)["status"] == "saved"
    copy.library.change(key, {"title": "Changed"})
    copy.sync()
    item = copy.item(key)
    assert (item["fields"]["title"], item["creators"][0]["pids"]) == ("Changed", [pid])
    assert "orcid" not in str(copy.library.objects)


@pytest.mark.parametrize("keep", ["local", "remote"])
def test_conflicts(copy: Setup, keep: str) -> None:
    key = copy.library.put("items", book("Title"))
    copy.sync()
    copy.zotero.failures = [500] * 100  # Nothing is uploaded until both have changed
    copy.save(key=key, version=copy.item(key)["version"], fields={"title": "Mine"})
    copy.library.change(key, {"title": "Theirs"})
    copy.zotero.failures = []
    copy.sync()
    assert copy.status()["conflicts"] == 1
    [conflict] = copy.ann.get(f"{ZOTERO}/conflicts").json()
    assert conflict["differences"] == [{"name": "title", "mine": "Mine", "theirs": "Theirs"}]
    assert copy.ann.post(f"{ZOTERO}/conflicts/{key}", json={"keep": keep}).status_code == 204
    copy.sync()
    expected = "Mine" if keep == "local" else "Theirs"
    assert copy.titles() == [expected]
    assert copy.library.objects["items"][key]["title"] == expected
    assert copy.ann.post(f"{ZOTERO}/conflicts/{key}", json={"keep": keep}).status_code == 404


def test_folders_in_the_trash(copy: Setup) -> None:
    library = copy.library
    above = library.put("collections", {"name": "Above", "parentCollection": False})
    below = library.put("collections", {"name": "Below", "parentCollection": above})
    key = library.put("items", book("Title", collections=[below]))
    copy.sync()
    assert copy.item(key)["folders"] == [below]
    library.change(above, {"deleted": True}, "collections")
    copy.sync()
    assert copy.item(key)["folders"] == []
    assert copy.ann.get(FOLDERS).json() == []
    library.change(above, {"deleted": False}, "collections")
    copy.sync()
    assert copy.item(key)["folders"] == [below]
    assert len(copy.ann.get(FOLDERS).json()) == 2


def test_settings_that_would_lose_something(copy: Setup, tmp_path: Path) -> None:
    key = copy.library.put("items", book("Title"))
    copy.library.attach(b"content", "a.pdf", key)
    copy.sync()
    other = copy.admin.put(SETTINGS, json={"address": "groups/8"})
    assert other.status_code == 400 and "new library" in other.json()["message"]

    # Another place for files: they are fetched again
    copy.configure(path=str(tmp_path / "elsewhere"))
    copy.sync()
    assert [path.read_bytes() for path in tmp_path.glob("elsewhere/books/*/a.pdf")] == [b"content"]

    copy.zotero.failures = [500] * 100
    copy.save(type="book", fields={"title": "New"})
    assert copy.admin.put(SETTINGS, json={"mode": "direct"}).status_code == 400
    copy.zotero.failures = []
    copy.sync()
    copy.configure(mode="direct")
    copy.mode = "direct"
    assert set(copy.titles()) == {"Title", "New"}
    copy.library.put("items", book("While there was no copy"))
    copy.configure(mode="copy")
    copy.mode = "copy"
    copy.sync()
    assert len(copy.titles()) == 3


def test_deleting_the_library_deletes_the_copy(copy: Setup) -> None:
    copy.library.attach(b"content", "a.pdf")
    copy.sync()
    directory = copy.app.core.settings.data_dir / "plugins" / "zotero"
    assert list(directory.glob("libraries/*.db")) and list(directory.glob("files/*/*/a.pdf"))
    copy.app.core.libraries.delete("books")
    copy.app.settle()
    assert not list(directory.glob("libraries/*")) and not list(directory.glob("files/*"))
    with copy.app.core.database.read() as connection:
        assert not connection.execute("SELECT * FROM secrets").fetchall()
        assert not connection.execute("SELECT * FROM library_settings").fetchall()
    assert len(copy.library.objects["items"]) == 1, "Nothing happens in Zotero"


def test_a_large_library_appears_in_parts(copy: Setup) -> None:
    for number in range(130):
        copy.library.put("items", book(f"Book {number}"))
    copy.sync()
    assert copy.ann.get(f"{ITEMS}/items").json()["total"] == 130


# Libraries without a copy


def test_a_key_that_gets_more_rights(direct: Setup, monkeypatch: pytest.MonkeyPatch) -> None:
    direct.zotero.can_write = False
    direct.configure()  # Asks Zotero again
    assert direct.status()["limit"] == "key"
    assert not direct.ann.get(ITEMS).json()["can_edit"]
    message = direct.admin.post(f"{SETTINGS}/check").json()["message"]
    assert "only be read: the key does not allow changes" in message
    direct.zotero.can_write = True
    monkeypatch.setattr(sys.modules["bibliograph_plugins.zotero.service"], "AFTER_SYNC", 0)
    assert direct.ann.post(f"{ITEMS}/refresh").status_code == 204
    assert direct.ann.get(ITEMS).json()["can_edit"]
    assert direct.save(type="book", fields={"title": "Mine"})["status"] == "saved"


def test_nothing_is_stored(direct: Setup) -> None:
    direct.library.put("items", book("Title"))
    assert direct.titles() == ["Title"]
    assert not list((direct.app.core.settings.data_dir / "plugins" / "zotero").glob("*/*"))
    with direct.app.core.libraries.open("books").read() as connection:
        assert connection.execute("SELECT COUNT(*) FROM references_items").fetchone()[0] == 0


def test_what_zotero_cannot_do(direct: Setup) -> None:
    for search in ("title:faust", "one OR two", "year:1990-1999"):
        response = direct.ann.get(f"{ITEMS}/items", params={"search": search})
        assert response.status_code == 400 and "local copy" in response.json()["message"], search
    assert not direct.ann.get(ITEMS).json()["schema"]["identifiers"]
    creators = [{"role": "author", "family": "Smith", "pids": ["https://orcid.org/0000-0002-1694-233X"]}]
    assert direct.save(type="book", creators=creators)["status"] == "invalid"


@pytest.mark.parametrize("mode", ["direct", "copy"])
def test_statements_are_not_possible_yet(request: pytest.FixtureRequest, mode: str) -> None:
    setup: Setup = request.getfixturevalue(mode)
    assert not setup.ann.get(ITEMS).json()["schema"]["statements"]
    statement = {"predicate": "http://purl.org/dc/terms/subject", "kind": "iri", "object": "http://example.org/x"}
    result = setup.save(type="book", statements=[statement])
    assert (result["status"], result["message"]) == ("invalid", "Items in this library cannot have relations")


def test_refused_and_missing_items(direct: Setup) -> None:
    refused = direct.save(type="book", fields={"title": "refuse this"})
    assert (refused["status"], refused["message"]) == ("refused", "Not this title")
    assert direct.save(key="ABCD2345", version=3, fields={"title": "x"})["status"] == "missing"
    assert direct.save(type="unknown")["status"] == "invalid"


def test_changes_of_others_are_noticed(direct: Setup) -> None:
    assert direct.titles() == []
    direct.ann.post(f"{ITEMS}/refresh")
    events: list[Any] = []
    direct.app.core.events.emit = events.append  # type: ignore[method-assign, assignment]
    direct.library.put("items", book("Title"))
    direct.ann.post(f"{ITEMS}/refresh")
    direct.ann.post(f"{ITEMS}/refresh")
    assert len(events) == 1 and events[0].many


def test_zotero_does_not_answer(direct: Setup) -> None:
    direct.ann.get(ITEMS)
    direct.zotero.failures = [500] * 3
    response = direct.ann.get(f"{ITEMS}/items")
    assert response.status_code == 502 and "reached" in response.json()["message"]
