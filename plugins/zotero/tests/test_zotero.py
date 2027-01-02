"""Libraries in Zotero. The other side is a server in memory that follows the rules of the real one."""

import re
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Identity, Right
from bibliograph.plugin_api import ItemAddresses, LibraryStore
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient
from zotero_replica import Replica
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
    runs: list[float] = field(default_factory=list)
    """When each synchronization of the library began that has ended"""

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
        # One that is still running may have read the library before the latest changes
        wait_until(lambda: any(began >= before for began in self.runs))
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
    return make_app(start_app, zotero, "clipboard", "duplicates", "folders", "search", "trash")


def make_app(start_app: StartApp, zotero: FakeZotero, *plugins: str) -> RunningApp:
    app = start_app("access_admin", "zotero", *plugins)
    admin = app.login("admin")
    response = admin.put(f"{ADMIN}/plugin-settings/zotero", json={"endpoint": zotero.endpoint})
    assert response.status_code == 204, response.text
    app.core.libraries.add("books", "Books", "zotero")
    app.core.access.set_library(app.core.access.add_project("books").id, "books")
    return app


@pytest.fixture
def runs(app: RunningApp, monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """When each synchronization of the library `books` began. It is added at the end."""
    result: list[float] = []
    service = sys.modules["bibliograph_plugins.zotero.service"].Service
    synchronize = service._synchronize

    def note(self: object, library_id: str) -> object:
        began = time.time()
        try:
            return synchronize(self, library_id)
        finally:
            if library_id == "books":
                result.append(began)

    monkeypatch.setattr(service, "_synchronize", note)
    return result


def make_setup(app: RunningApp, zotero: FakeZotero, runs: list[float], mode: str) -> Setup:
    setup = Setup(app, zotero, app.login("admin"), app.add_user("ann", "books", Right.EDIT), mode, runs=runs)
    setup.configure(address="https://www.zotero.org/groups/7/some-name", api_key=KEY, mode=mode)
    return setup


@pytest.fixture(params=["copy", "direct"])
def setup(request: pytest.FixtureRequest, app: RunningApp, zotero: FakeZotero, runs: list[float]) -> Setup:
    return make_setup(app, zotero, runs, request.param)


@pytest.fixture
def copy(app: RunningApp, zotero: FakeZotero, runs: list[float]) -> Setup:
    return make_setup(app, zotero, runs, "copy")


@pytest.fixture
def direct(app: RunningApp, zotero: FakeZotero, runs: list[float]) -> Setup:
    return make_setup(app, zotero, runs, "direct")


def book(title: str, **more: Any) -> Json:
    return {"itemType": "book", "title": title, **more}


# Both modes


def people(setup: Setup, key: str) -> list[tuple[str, str | None, str | None]]:
    found = setup.ann.get(f"{ITEMS}/items/{key}/people").json()
    return sorted((each["name"], each["created"], each["modified"]) for each in found)


def test_people_of_a_group(setup: Setup) -> None:
    library, old = setup.library, {"dateAdded": "2020-01-01T00:00:00Z", "dateModified": "2020-01-01T00:00:00Z"}
    key = library.put("items", book("One", **old))
    library.author = (2, "ben")
    library.change(key, {"title": "Two"})
    setup.sync()
    created = people(setup, key)[0][1]
    assert created and created.startswith("2020-01-01T00:00:00")
    assert people(setup, key) == [("ann", created, None), ("ben", None, "")]


def test_people_who_are_users(copy: Setup) -> None:
    """Somebody who works in Zotero and here is the same person, and Zotero's word about uploads does not count."""
    access = copy.app.core.access
    ben = access.add_user("ben", "a long password", name="Ben Two")
    access.connect(ben, "zotero", Identity("2", "ben"))
    item = copy.save(type="book", fields={"title": "One"})["current"]
    copy.sync()
    assert people(copy, item["key"]) == [("ann", item["created"], None)]
    library = copy.library
    library.author = (2, "ben")
    library.change(item["key"], {"title": "Two", "dateModified": "2030-01-01T00:00:00Z"})
    copy.sync()
    assert people(copy, item["key"]) == [
        ("Ben Two", None, "2030-01-01T00:00:00+00:00"),
        ("ann", item["created"], None),
    ]
    # Somebody has a new name at Zotero, which also counts for items from before
    library.author = (3, "eve")
    other = library.put("items", book("Three"))
    copy.sync()
    library.author = (3, "eva")
    library.put("items", book("Four"))
    copy.sync()
    assert [name for name, _, _ in people(copy, other)] == ["eva"]


@pytest.mark.parametrize("mode", ["copy", "direct"])
def test_people_in_the_knowledge_graph(start_app: StartApp, zotero: FakeZotero, mode: str) -> None:
    """They have the address of their profile. Without a copy, Zotero would be asked for every item, so they are missing."""
    app = make_app(start_app, zotero, "graph", "relations")
    zotero.library.put("items", book("One"))
    setup = make_setup(app, zotero, [], mode)
    wait_until(lambda: setup.titles() == ["One"])
    text = "SELECT ?who { ?item <https://bibliograph.org/ns/createdBy> ?who }"
    body = {"text": text, "libraries": ["books"], "private": True}
    found = app.add_user("mia", "books", Right.MANAGE).post("/api/v1/plugins/graph/queries", json=body)
    assert found.status_code == 200, found.text
    people = [row[0]["text"] for row in found.json()["rows"]]
    assert people == (["https://www.zotero.org/ann"] if mode == "copy" else [])


def test_people_are_not_recorded(copy: Setup) -> None:
    copy.admin.put(f"{ADMIN}/plugin-settings/references", json={"people": "keep"})
    key = copy.library.put("items", book("One"))
    copy.sync()
    assert people(copy, key) == []


def test_people_are_not_shown(setup: Setup) -> None:
    setup.admin.put(f"{ADMIN}/plugin-settings/references", json={"people": "delete"})
    key = setup.library.put("items", book("One"))
    setup.sync()
    assert people(setup, key) == []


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


def test_web_page_of_a_group(setup: Setup) -> None:
    info = setup.ann.get(f"{ITEMS}/info").json()
    assert (info["system"], info["web_page"]) == ("Zotero", "https://www.zotero.org/groups/7")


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

    # Changing what is in the file
    opened = setup.ann.get(f"{ITEMS}/items/{mine}/file")
    file, seen = f"{ITEMS}/items/{mine}/file", opened.headers["etag"].strip('"')
    changed = setup.ann.put(file, params={"seen": seen}, content=b"changed")
    assert changed.status_code == 200, changed.text
    assert setup.ann.get(file).content == b"changed"
    assert setup.ann.put(file, params={"seen": seen}, content=b"late").status_code == 409
    setup.sync()
    assert setup.library.files[mine] == b"changed"
    assert setup.library.objects["items"][mine]["filename"] == "_mine.txt"
    assert setup.ann.get(file).content == b"changed"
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


def test_public_access(setup: Setup) -> None:
    """Visitors read the copy, and send nothing to Zotero."""
    setup.library.put("items", book("Title"))
    setup.sync()
    assert setup.admin.put("/api/v1/plugins/public_access", json={"enabled": True}).status_code == 204
    response = setup.admin.put(f"{ADMIN}/library-settings/books/public_access", json={"open": True})
    if setup.mode == "direct":
        assert response.status_code == 400
        assert "no copy" in response.json()["message"]
        return
    assert response.status_code == 204, response.text
    setup.zotero.requests.clear()
    visitor = setup.app.client
    assert [each["title"] for each in visitor.get(f"{ITEMS}/items").json()["items"]] == ["Title"]
    assert not visitor.get(ITEMS).json()["can_edit"]
    assert visitor.post(f"{ZOTERO}/synchronize").status_code == 401
    assert setup.zotero.requests == []
    # Without the copy, the library is closed again
    setup.configure(mode="direct")
    assert visitor.get(f"{ITEMS}/items").status_code == 404


def test_settings(setup: Setup) -> None:
    [shown] = [each for each in setup.admin.get(f"{ADMIN}/library-settings").json() if each["plugin"] == "zotero"]
    assert shown["stored"] == ["api_key"] and KEY not in str(shown)
    # Only administrators see the settings of a connection
    assert setup.ann.get(f"{ADMIN}/library-settings").json() == []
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


def test_only_a_copy_can_be_read_at_once(setup: Setup) -> None:
    content = setup.app.core.services.one(LibraryStore).open("books", None)
    assert content.can_read_all() == (setup.mode == "copy")


def test_what_zotero_cannot_do(direct: Setup) -> None:
    for search in ("title:faust", "one OR two", "year:1990-1999"):
        response = direct.ann.get(f"{ITEMS}/items", params={"search": search})
        assert response.status_code == 400 and "local copy" in response.json()["message"], search
    assert not direct.ann.get(ITEMS).json()["schema"]["identifiers"]
    creators = [{"role": "author", "family": "Smith", "pids": ["https://orcid.org/0000-0002-1694-233X"]}]
    assert direct.save(type="book", creators=creators)["status"] == "invalid"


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


# Relations: Zotero's own field for related items, and a note with all other statements

MARK = "bibliograph:relations"
RELATED = "http://purl.org/dc/elements/1.1/relation"
CITES = "http://purl.org/spar/cito/citesAsEvidence"
PAGES = "http://purl.org/ontology/bibo/pages"
SAME = "http://www.w3.org/2002/07/owl#sameAs"
REPLACES = "http://purl.org/dc/terms/replaces"
OWN = "http://zotero.org/groups/7/items/"
PAGE = {"predicate": PAGES, "kind": "text", "object": "4"}


def to_item(key: str, predicate: str = CITES, **more: Any) -> Json:
    return {"predicate": predicate, "kind": "item", "object": key, **more}


def to_iri(iri: str, predicate: str = CITES) -> Json:
    return {"predicate": predicate, "kind": "iri", "object": iri}


def state(setup: Setup, key: str, *statements: Json, **more: Any) -> Json:
    """Give an item statements, and return it."""
    result = setup.save(key=key, version=setup.item(key)["version"], statements=list(statements), **more)
    assert result["status"] == "saved", result
    setup.sync()
    item: Json = result["current"]
    return item


def stated(setup: Setup, key: str) -> list[tuple[str, str]]:
    """Predicates and objects."""
    return [(each["predicate"], each["object"]) for each in setup.item(key)["statements"]]


def notes(setup: Setup, parent: str) -> list[Json]:
    return [
        item
        for item in setup.library.objects["items"].values()
        if item.get("parentItem") == parent and {"tag": MARK} in item["tags"] and not item.get("deleted")  # type: ignore[operator]
    ]


def two(setup: Setup) -> tuple[str, str]:
    keys = setup.library.put("items", book("One")), setup.library.put("items", book("Two & <more>"))
    setup.sync()
    return keys


def related(setup: Setup, key: str) -> Any:
    return setup.library.objects["items"][key]["relations"]


# Relations, in both modes


def test_related_items(setup: Setup) -> None:
    one, two_ = two(setup)
    state(setup, one, to_item(two_, RELATED))
    assert related(setup, one) == {"dc:relation": OWN + two_}
    assert related(setup, two_) == {"dc:relation": OWN + one}, "As in Zotero"
    assert (stated(setup, one), stated(setup, two_)) == ([(RELATED, two_)], [(RELATED, one)])
    assert not notes(setup, one)

    state(setup, two_)
    assert (related(setup, one), related(setup, two_)) == ({}, {})
    assert stated(setup, one) == []


def test_related_items_that_are_saved_together(setup: Setup) -> None:
    setup.sync()
    changes = [
        {"key": "AAAA2222", "type": "book", "statements": [to_item("BBBB2222", RELATED), to_item("BBBB2222")]},
        {"key": "BBBB2222", "type": "book", "statements": [to_item("AAAA2222")]},
    ]
    results = setup.ann.post(f"{ITEMS}/items", json=changes).json()
    assert [each["status"] for each in results] == ["saved", "saved"]
    assert stated(setup, "BBBB2222") == [(RELATED, "AAAA2222"), (CITES, "AAAA2222")]
    assert [each["current"]["version"] for each in results] == [setup.item(each["key"])["version"] for each in results]
    setup.sync()
    assert related(setup, "BBBB2222") == {"dc:relation": f"{OWN}AAAA2222"}
    assert len(notes(setup, "AAAA2222")) == len(notes(setup, "BBBB2222")) == 1


def test_other_statements_are_in_a_note(setup: Setup) -> None:
    one, two_ = two(setup)
    comment = {
        "predicate": "http://purl.org/dc/terms/subject",
        "kind": "text",
        "object": "a < b\u2028c",
        "language": "en",
    }
    item = state(setup, one, to_item(two_, qualifiers=[PAGE]), comment)
    assert item["statements"][0]["qualifiers"][0]["object"] == "4"
    assert setup.item(one)["statements"] == item["statements"]
    assert setup.item(one)["version"] >= item["version"]
    [note] = notes(setup, one)
    text = note["note"]
    assert f'<li>cites as evidence: <a href="{OWN}{two_}">Two &amp; &lt;more&gt;</a> (pages: 4)</li>' in text
    assert f"\n&lt;{OWN}{one}&gt; &lt;{CITES}&gt; &lt;{OWN}{two_}&gt; .\n" in text
    assert "&lt;urn:uuid:" in text
    # It is not one of the notes that users have written
    assert setup.ann.get(f"{ITEMS}/items/{one}/children").json() == []
    assert setup.ann.get(f"{ITEMS}/items", params={"trashed": True}).json()["total"] == 0

    # A change of something else leaves the note alone
    version = note["version"]
    result = setup.save(key=one, version=setup.item(one)["version"], fields={"title": "Changed"})
    assert result["current"]["statements"] == item["statements"]
    setup.sync()
    assert notes(setup, one)[0]["version"] == version

    state(setup, one)
    assert (stated(setup, one), notes(setup, one)) == ([], [])
    assert setup.ann.get(f"{ITEMS}/items", params={"trashed": True}).json()["total"] == 0


def make_private(setup: Setup, *predicates: str) -> None:
    url = "/api/v1/plugins/access_admin/plugin-settings/relations"
    values = {"private": "\n".join(predicates)}
    assert setup.app.login("admin").put(url, json=values).status_code < 300


def test_private_statements_stay_here(copy: Setup) -> None:
    rating, remark = "https://example.org/rating", "https://example.org/remark"
    make_private(copy, rating, remark)
    one, two_ = two(copy)
    private = {"predicate": rating, "kind": "text", "object": "hidden"}
    detail = {"predicate": remark, "kind": "text", "object": "hidden"}
    state(copy, one, private)
    assert notes(copy, one) == []
    state(copy, one, private, to_item(two_, qualifiers=[PAGE, detail]), to_iri("https://example.org/a"))
    [note] = notes(copy, one)
    assert CITES in note["note"] and "hidden" not in note["note"] and "example.org/r" not in note["note"]

    # What others change in Zotero does not remove them
    copy.library.put("items", {**copy.library.objects["items"][one], "title": "Changed in Zotero"})
    copy.sync()
    item = copy.item(one)
    assert item["fields"]["title"] == "Changed in Zotero"
    assert str(item["statements"]).count("hidden") == 2 and len(item["statements"]) == 3


def test_statements_that_become_private(copy: Setup) -> None:
    one, two_ = two(copy)
    state(copy, one, to_item(two_), to_iri("https://example.org/a", PAGES))
    make_private(copy, CITES)
    assert CITES in notes(copy, one)[0]["note"]
    assert copy.save(key=one, version=copy.item(one)["version"], fields={"title": "Changed"})["status"] == "saved"
    copy.sync()
    [note] = notes(copy, one)
    assert CITES not in note["note"] and PAGES in note["note"]
    assert len(stated(copy, one)) == 2
    state(copy, one, to_iri("https://example.org/a", PAGES))
    assert len(stated(copy, one)) == 1


def test_private_statements_need_a_copy(direct: Setup) -> None:
    make_private(direct, CITES)
    one, two_ = two(direct)
    result = direct.save(key=one, version=direct.item(one)["version"], statements=[to_item(two_)])
    assert result["status"] in ("refused", "invalid") and "private" in result["message"]


def test_nobody_forges_who_created_an_item(setup: Setup) -> None:
    one, two_ = two(setup)
    state(setup, one, to_item(two_))
    [note] = notes(setup, one)
    line = f"&lt;{OWN}{one}&gt; &lt;https://bibliograph.org/ns/createdBy&gt; &lt;https://example.org/x&gt; ."
    setup.library.put("items", {**note, "note": note["note"].replace("</pre>", f"\n{line}</pre>")})
    setup.sync()
    assert stated(setup, one) == [(CITES, two_)]


def test_changes_in_zotero(setup: Setup) -> None:
    one, two_ = two(setup)
    state(setup, one, to_item(two_), to_iri("urn:x:1"))
    [note] = notes(setup, one)
    line = f"&lt;{OWN}{one}&gt; &lt;{CITES}&gt; &lt;urn:x:{{}}&gt; ."
    text = note["note"].replace(line.format(1), f"{line.format(2)}\nWritten by hand")
    # The editor of Zotero puts notes into an element, and users write around our part
    text = f'<div data-schema-version="9"><ul><li>Mine</li></ul>\n{text}\n<p>Also mine</p></div>'
    setup.library.change(note["key"], {"note": text})
    setup.sync()
    assert stated(setup, one) == [(CITES, two_), (CITES, "urn:x:2")]

    state(setup, one, to_iri("urn:x:3"))
    text = notes(setup, one)[0]["note"]
    assert "<li>Mine</li>" in text and "<p>Also mine</p></div>" in text and "Written by hand" in text
    assert text.count("<pre>") == 1 and text.count("<ul>") == 2 and "urn:x:2" not in text

    before = setup.item(one)["version"]
    setup.library.change(note["key"], {"deleted": True})
    setup.sync()
    assert stated(setup, one) == []
    if setup.mode == "copy":
        assert setup.item(one)["version"] > before
    setup.library.change(note["key"], {"deleted": False})
    setup.sync()
    assert stated(setup, one) == [(CITES, "urn:x:3")]
    setup.library.delete("items", note["key"])
    setup.sync()
    assert stated(setup, one) == []


def edited(note: str, phrase: str) -> str:
    """A note after somebody has added a phrase below the list in the Zotero app, which was seen on 2026-12-27."""
    note = note.replace("<ul><li>", "<ul>\n<li>\n").replace("</li><li>", "\n</li>\n<li>\n")
    note = note.replace("</li></ul>", f"\n</li>\n</ul>\n<p>{phrase}</p>").replace("  ", " &nbsp;")
    note = re.sub(r'(<a href="[^"]*")', r'\1 rel="noopener noreferrer nofollow"', note)
    return f'<div data-schema-version="9">{note}\n</div>'


def test_the_note_editor_of_zotero(setup: Setup) -> None:
    one, two_ = two(setup)
    text = "two  spaces,   three, one\u00a0that does not break, \\u0020 \\\\"
    subject = {"predicate": "http://purl.org/dc/terms/subject", "kind": "text", "object": text}
    before = state(setup, one, to_item(two_, qualifiers=[{**PAGE, "object": "4  f."}]), subject)["statements"]
    [note] = notes(setup, one)
    lines = note["note"].partition("<pre>")[2]
    assert "  " not in lines and "\u00a0" not in lines
    setup.library.change(note["key"], {"note": edited(note["note"], "A phrase")})
    setup.sync()
    assert setup.item(one)["statements"] == before
    assert setup.item(one)["statements"][1]["object"] == text

    state(setup, one, *before, to_iri("urn:x:1"))
    [note] = notes(setup, one)
    assert note["note"].count("<ul>") == note["note"].count("<pre>") == note["note"].count("A phrase") == 1
    assert "Two &amp; &lt;more&gt;</a> (pages: 4" in note["note"], "The title comes from the list"
    # A list that somebody has added next to the lines is not ours
    setup.library.change(note["key"], {"note": note["note"].replace("<pre>", "<ul><li>Mine</li></ul><pre>")})
    setup.sync()
    state(setup, one, to_iri("urn:x:1"))
    [note] = notes(setup, one)
    assert "<li>Mine</li>" in note["note"] and note["note"].count("<ul>") == 2 and "pages" not in note["note"]


def test_a_damaged_note(setup: Setup) -> None:
    one, two_ = two(setup)
    state(setup, one, to_item(two_))
    [note] = notes(setup, one)
    setup.library.change(note["key"], {"note": "<p>Something else</p>"})
    setup.sync()
    if setup.mode == "copy":
        assert stated(setup, one) == [(CITES, two_)], "The last ones that are known"
    version = setup.item(one)["version"]
    result = setup.save(key=one, version=version, statements=[to_iri("urn:x:1")])
    assert result["status"] in ("invalid", "refused") and "has lost the lines" in result["message"]
    assert setup.save(key=one, version=setup.item(one)["version"], fields={"title": "New"})["status"] == "saved"
    setup.sync()
    assert notes(setup, one)[0]["note"] == "<p>Something else</p>"


def test_several_notes_and_merged_items(setup: Setup) -> None:
    """Two people can create a note at the same time, and Zotero moves the notes when users merge two items."""
    one, two_ = two(setup)
    state(setup, one, to_iri("urn:x:1"))
    state(setup, two_, to_iri("urn:x:1"), to_iri("urn:x:2"))
    [moved] = notes(setup, two_)
    setup.library.change(moved["key"], {"parentItem": one})
    setup.library.change(one, {"relations": {"dc:replaces": OWN + two_}})
    setup.library.delete("items", two_)
    setup.sync()
    item = setup.item(one)
    replaces = {"predicate": REPLACES, "kind": "item", "object": two_}
    assert sorted(stated(setup, one)) == [(REPLACES, two_), (CITES, "urn:x:1"), (CITES, "urn:x:2")]
    assert not any(each["subject"] for each in item["statements"])

    state(setup, one, to_iri("urn:x:2"), to_iri("urn:x:3"), replaces)
    assert sorted(stated(setup, one)) == [(REPLACES, two_), (CITES, "urn:x:2"), (CITES, "urn:x:3")]
    assert related(setup, one) == {"dc:replaces": OWN + two_}

    # Without the property, the statements must not be about an item that is gone
    state(setup, one, to_iri("urn:x:2"))
    assert related(setup, one) == {}
    setup.library.change(one, {"extra": "New"})
    setup.sync()
    [statement] = setup.item(one)["statements"]
    assert (statement["object"], statement["subject"]) == ("urn:x:2", "")


def test_items_that_were_merged(setup: Setup) -> None:
    """Zotero has a property of its own for them, by which it finds the item that remains."""
    one, two_ = two(setup)
    replaces = {"predicate": REPLACES, "kind": "item", "object": two_}
    state(setup, one, replaces, to_iri("urn:x:1"))
    assert related(setup, one) == {"dc:replaces": OWN + two_}
    assert "replaces" not in notes(setup, one)[0]["note"]
    assert sorted(stated(setup, one)) == [(REPLACES, two_), (CITES, "urn:x:1")]
    # Of an item in another library, Zotero knows nothing
    state(setup, one, {**replaces, "object": "elsewhere/ABCD2345"})
    assert related(setup, one) == {}
    assert [predicate for predicate, _ in stated(setup, one)] == [REPLACES]


def test_merge_two_items_and_undo(setup: Setup) -> None:
    """The plugin `duplicates` knows nothing about Zotero, but Zotero has to understand the result."""
    one, two_ = two(setup)
    other = setup.library.put("items", book("Other"))
    note = setup.library.put("items", {"itemType": "note", "note": "<p>Text</p>", "parentItem": two_})
    setup.sync()
    state(setup, two_, {"predicate": RELATED, "kind": "item", "object": other}, to_iri("urn:x:1"))
    before = {key: stated(setup, key) for key in (one, two_, other)}

    path = f"/api/v1/plugins/duplicates/libraries/books/items/{one}"
    others = {"items": [{"library": "books", "key": two_}]}
    items = setup.ann.post(f"{path}/comparison", json=others).json()["items"]
    chosen = [{name: each[name] for name in ("library", "key", "version")} for each in items]
    merged = setup.ann.post(f"{path}/merger", json={"items": chosen, "choices": {"title": 1}}).json()
    assert merged["libraries"] == [{"name": "Books", "trashed": 1, "problem": ""}]
    setup.sync()
    objects = setup.library.objects["items"]
    assert objects[one]["title"] == "Two & <more>"
    assert related(setup, one) == {"dc:relation": OWN + other, "dc:replaces": OWN + two_}
    assert related(setup, other) == {"dc:relation": OWN + one}
    assert objects[note]["parentItem"] == one
    assert objects[two_]["deleted"]
    assert sorted(stated(setup, one)) == [(RELATED, other), (REPLACES, two_), (CITES, "urn:x:1")]

    undone = setup.ann.post("/api/v1/plugins/duplicates/libraries/books/separation", json={"former": merged["former"]})
    assert undone.json() == {"failed": []}
    setup.sync()
    assert {key: stated(setup, key) for key in before} == before
    assert (objects[one]["title"], objects[note]["parentItem"]) == ("One", two_)
    assert not objects[two_].get("deleted")
    assert related(setup, one) == {}


def test_what_belongs_to_zotero(setup: Setup) -> None:
    original = "http://zotero.org/users/5/items/ABCD2345"
    elsewhere = "http://zotero.org/groups/9/items/ABCD2345"
    relations = {"owl:sameAs": original, "dc:relation": [elsewhere], "mendeleyDB:documentUUID": "x"}
    key = setup.library.put("items", book("One", relations=relations))
    setup.sync()
    [same] = setup.item(key)["statements"]
    assert (same["predicate"], same["kind"], same["object"]) == (SAME, "iri", original)
    result = setup.save(key=key, version=setup.item(key)["version"], statements=[])
    assert result["status"] in ("invalid", "refused") and "copy of another one" in result["message"]
    state(setup, key, same, to_iri("urn:x:1"))
    assert related(setup, key) == relations


def test_a_new_copy(setup: Setup) -> None:
    """Zotero keeps in its own field that an item is a copy of another one, but only for addresses of Zotero."""
    setup.sync()
    original = "http://zotero.org/groups/9/items/ABCD2345"
    changes = [
        {"key": "AAAA2222", "type": "book", "statements": [to_iri(original, SAME)]},
        {"key": "BBBB2222", "type": "book", "statements": [to_item("own/K1", SAME)]},
    ]
    results = setup.ann.post(f"{ITEMS}/items", json=changes).json()
    assert [each["status"] for each in results] == ["saved", "saved"], results
    setup.sync()
    assert related(setup, "AAAA2222") == {"owl:sameAs": original}
    assert (stated(setup, "AAAA2222"), notes(setup, "AAAA2222")) == ([(SAME, original)], [])
    assert related(setup, "BBBB2222") == {}
    [note] = notes(setup, "BBBB2222")
    assert "urn:x-bibliograph:own:K1" in note["note"]

    # Only Zotero can remove what is in its field, so what users enter later is in a note
    one, _ = two(setup)
    state(setup, one, to_iri(original, SAME))
    assert related(setup, one) == {} and stated(setup, one) == [(SAME, original)]
    state(setup, one)
    assert stated(setup, one) == []


def test_an_original_and_its_copy(setup: Setup) -> None:
    app = setup.app
    app.core.libraries.add("own", "Own")
    app.core.access.set_library(app.core.access.find_project("books").id, "own")
    one, _ = two(setup)
    body = {"library": "books", "items": [one]}
    job = setup.ann.post("/api/v1/plugins/clipboard/libraries/own/copies", json=body).json()["job"]
    store = app.core.jobs.manager.store
    wait_until(lambda: (found := store.get(job)) and found.finished)
    found = store.get(job)
    assert found and isinstance(found.result, dict), found
    assert found.result["problems"] == []
    setup.sync()
    own = "/api/v1/plugins/references/libraries/own/items"
    [row] = setup.ann.get(own).json()["items"]
    [same] = setup.ann.get(f"{own}/{row['key']}").json()["statements"]
    assert (same["predicate"], same["object"]) == (SAME, f"books/{one}")
    assert stated(setup, one) == [(SAME, f"own/{row['key']}")]


def test_copy_a_folder_to_zotero_and_back(setup: Setup, tmp_path: Path) -> None:
    libraries = setup.app.core.libraries
    project = setup.app.core.access.find_project("books").id
    for library in ("own", "back"):
        libraries.add(library, library)
        setup.app.core.access.set_library(project, library)

    def copy_folder(source: str, target: str, folder: str) -> None:
        body = {"library": source, "source_folder": folder}
        job = setup.ann.post(f"/api/v1/plugins/clipboard/libraries/{target}/copies", json=body).json()["job"]
        store = setup.app.core.jobs.manager.store
        wait_until(lambda: (found := store.get(job)) and found.finished)
        finished = store.get(job)
        assert finished and isinstance(finished.result, dict), finished and finished.error
        assert (finished.result["copied"], finished.result["folders"], finished.result["problems"]) == (2, 2, [])

    folders = [{"key": "A", "name": "Above"}, {"key": "B", "name": "Below", "parent": "A"}]
    setup.ann.post("/api/v1/plugins/folders/libraries/own/folders", json=folders)
    own = "/api/v1/plugins/references/libraries/own"
    setup.ann.post(f"{own}/items", json=[{"key": "K", "type": "book", "fields": {"title": "T"}, "folders": ["B"]}])
    assert setup.ann.post(f"{own}/items/K/files", params={"name": "in.txt"}, content=b"in").status_code == 200
    path = tmp_path / "alone.txt"
    path.write_bytes(b"alone")
    alone = setup.app.core.services.one(LibraryStore).open("own", None).add_file(path, "alone.txt", "text/plain", None)
    membership = {"items": [alone], "add": ["A"]}
    setup.ann.post("/api/v1/plugins/folders/libraries/own/membership", json=membership)

    copy_folder("own", "books", "A")
    setup.sync()
    collections = {each["name"]: each for each in setup.library.objects["collections"].values()}
    assert collections["Below"]["parentCollection"] == collections["Above"]["key"]
    objects = setup.library.objects["items"].values()
    [single] = [each for each in objects if each.get("filename") == "alone.txt"]
    assert single["collections"] == [collections["Above"]["key"]] and "parentItem" not in single
    assert single["linkMode"] == "imported_file"
    [inside] = [each for each in objects if each.get("filename") == "in.txt"]
    files = setup.library.files
    assert (files[str(single["key"])], files[str(inside["key"])]) == (b"alone", b"in")

    copy_folder("books", "back", str(collections["Above"]["key"]))
    back = "/api/v1/plugins/references/libraries/back/items"
    rows = {row["title"]: row["key"] for row in setup.ann.get(back).json()["items"]}
    assert rows.keys() == {"T", "alone.txt"}
    assert setup.ann.get(f"{back}/{rows['alone.txt']}/file").content == b"alone"
    [child] = [each for each in setup.ann.get(f"{back}/{rows['T']}/children").json() if each["type"] == "attachment"]
    assert setup.ann.get(f"{back}/{child['key']}/file").content == b"in"


def test_items_in_other_libraries(setup: Setup) -> None:
    setup.app.core.libraries.add("own", "Own")
    setup.app.core.libraries.add("copies", "Copies", "zotero")
    response = setup.admin.put(
        "/api/v1/plugins/access_admin/library-settings/copies/zotero",
        json={"address": "groups/9", "api_key": KEY, "mode": "direct"},
    )
    assert response.status_code == 204, response.text
    one, _ = two(setup)
    state(setup, one, to_item("own/K1"), to_item("copies/ABCD2345"), to_item("copies/ABCD2345", RELATED))
    assert [each for _, each in stated(setup, one)] == ["own/K1", "copies/ABCD2345", "copies/ABCD2345"]
    text = notes(setup, one)[0]["note"]
    assert "urn:x-bibliograph:own:K1" in text and "http://zotero.org/groups/9/items/ABCD2345" in text


def test_limits(setup: Setup) -> None:
    one, two_ = two(setup)
    note = setup.library.put("items", {"itemType": "note", "note": "Text", "parentItem": one})
    setup.sync()
    state(setup, note, to_item(two_, RELATED))
    assert related(setup, two_) == {"dc:relation": OWN + note}
    version = setup.item(note)["version"]
    result = setup.save(key=note, version=version, statements=[to_iri("urn:x:1")])
    assert result["status"] in ("invalid", "refused") and "notes and attachments" in result["message"]

    long = [{"predicate": CITES, "kind": "text", "object": f"{number} {'x' * 900}"} for number in range(300)]
    result = setup.save(key=one, version=setup.item(one)["version"], statements=long)
    assert result["status"] in ("invalid", "refused") and "more relations" in result["message"]
    result = setup.save(key=one, version=setup.item(one)["version"], statements=[to_item(one)])
    assert result["status"] == "invalid", "An item cannot be related to itself"


def test_trash_and_deletion_with_relations(setup: Setup) -> None:
    one, two_ = two(setup)
    state(setup, one, to_item(two_))
    row = next(each for each in setup.ann.get(f"{ITEMS}/items").json()["items"] if each["key"] == one)
    # The table may know another version than the editor
    result = setup.save(key=one, version=row["version"], trashed=True)
    assert result["status"] == "saved"
    setup.sync()
    [result] = setup.ann.post(f"{ITEMS}/deleted-items", json={one: setup.item(one)["version"]}).json()
    assert result["status"] == "saved", result
    setup.sync()
    assert list(setup.library.objects["items"]) == [two_]


def test_strange_notes_are_read_quickly(setup: Setup) -> None:
    one, _ = two(setup)
    for text in ("<pre></pre>" * 10_000, "<ul>" * 25_000 + "</ul><pre>x</pre>", "<pre>" + "x\n" * 60_000 + "</pre>"):
        setup.library.put("items", {"itemType": "note", "note": text, "parentItem": one, "tags": [{"tag": MARK}]})
    setup.sync()
    started = time.monotonic()
    state(setup, one, to_iri("urn:x:1"))
    assert stated(setup, one) == [(CITES, "urn:x:1")]
    assert time.monotonic() - started < 20


# Relations in libraries with a copy


def test_changes_of_both_sides_are_combined(copy: Setup) -> None:
    one, two_ = two(copy)
    item = state(copy, one, to_iri("urn:x:1"), to_iri("urn:x:2"), to_item(two_, qualifiers=[PAGE]))
    qualified = item["statements"][2]
    [note] = notes(copy, one)
    copy.zotero.failures = [500] * 100
    changed = {**qualified, "qualifiers": [PAGE, {**PAGE, "object": "5"}]}
    result = copy.save(
        key=one, version=copy.item(one)["version"], statements=[to_iri("urn:x:2"), changed, to_iri("urn:x:3")]
    )
    assert result["status"] == "saved"
    lines = note["note"].splitlines()
    gone = [line for line in lines if "urn:x:2" not in line or line.startswith("<ul>")]
    copy.library.change(note["key"], {"note": "\n".join(gone)})
    copy.zotero.failures = []
    copy.sync()
    copy.sync()
    assert copy.status()["conflicts"] == 0
    assert sorted(each for _, each in stated(copy, one)) == sorted([two_, "urn:x:3"])
    [now] = [each for each in copy.item(one)["statements"] if each["object"] == two_]
    assert [each["object"] for each in now["qualifiers"]] == ["4", "5"]
    assert "Two &amp; &lt;more&gt;</a>" in notes(copy, one)[0]["note"], "The title stays"

    # Nothing is said about a statement that somebody has removed
    copy.zotero.failures = [500] * 100
    more = {**now, "qualifiers": [*now["qualifiers"], {**PAGE, "object": "6"}]}
    assert copy.save(key=one, version=copy.item(one)["version"], statements=[more])["status"] == "saved"
    [note] = notes(copy, one)
    kept = [line for line in note["note"].splitlines() if qualified["id"] not in line and two_ not in line]
    copy.library.change(note["key"], {"note": "\n".join([*kept, "</pre>" if "</pre>" not in kept[-1] else ""])})
    copy.zotero.failures = []
    copy.sync()
    copy.sync()
    assert stated(copy, one) == []


def test_relations_from_before_are_read(copy: Setup) -> None:
    """The store has the items of a library already when an update lets it read relations."""
    one, two_ = two(copy)
    copy.library.change(one, {"relations": {"dc:relation": OWN + two_}})
    copy.sync()
    with copy.app.core.libraries.open("books").write() as connection:
        connection.execute("DELETE FROM references_statements")
    assert stated(copy, one) == []
    [path] = (copy.app.core.settings.data_dir / "plugins" / "zotero" / "libraries").glob("*.db")
    Replica(path).set_meta("bibliograph_content", "")
    copy.configure(minutes=16)
    copy.sync()
    assert stated(copy, one) == [(RELATED, two_)]


# Relations in libraries without a copy


def test_somebody_else_changes_the_note(direct: Setup) -> None:
    one, _ = two(direct)
    state(direct, one, to_iri("urn:x:1"))
    seen = direct.item(one)
    [note] = notes(direct, one)
    direct.library.change(note["key"], {"note": note["note"].replace("urn:x:1", "urn:x:2")})
    result = direct.save(key=one, version=seen["version"], statements=[to_iri("urn:x:3")])
    assert result["status"] == "conflict"
    assert [each["object"] for each in result["current"]["statements"]] == ["urn:x:2"]


def test_many_items_need_few_requests(direct: Setup) -> None:
    keys = [direct.library.put("items", book(f"Book {number}")) for number in range(20)]
    state(direct, keys[0], to_iri("urn:x:1"))
    direct.zotero.requests.clear()
    changes = [{"key": key, "version": direct.item(key)["version"], "tags": ["x"]} for key in keys]
    direct.zotero.requests.clear()
    results = direct.ann.post(f"{ITEMS}/items", json=changes).json()
    assert {each["status"] for each in results} == {"saved"}
    assert len(results[0]["current"]["statements"]) == 1
    assert len(direct.zotero.requests) < 12
