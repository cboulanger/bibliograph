"""Suggestions for the add-in for Word, from libraries in a simulated Zotero."""

import time
from collections.abc import Callable, Iterator
from typing import Any
from xml.etree import ElementTree

import pytest
from bibliograph.access import Right
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient
from zotero_replica.testing import FakeZotero

from conftest import StartApp

KEY = "a-key-for-tests"
PLUGIN = "/api/v1/plugins/word_citations"
ADMIN = "/api/v1/plugins/access_admin"
ITEMS = "/api/v1/plugins/references/libraries"

Json = dict[str, Any]


def book(title: str, date: str, *authors: str, **more: Any) -> Json:
    creators = [{"creatorType": "author", "firstName": "N.", "lastName": name} for name in authors]
    return {"itemType": "book", "title": title, "date": date, "creators": creators, **more}


BOOKS = [
    book("Rechtssoziologie", "1972", "Luhmann", abstractNote="Long"),
    book("Das Recht der Gesellschaft", "1993", "Luhmann"),
    book("Über Luhmann", "2001", "Müller", "Li"),
    book("Law & <Society>", "n.d.", "O'Neill"),
]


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
    """The library `books` in Zotero with a copy, and `own`, which belongs to Bibliograph."""
    app = start_app("access_admin", "zotero", "word_citations")
    for data in BOOKS:
        zotero.library.put("items", data)
    admin = app.login("admin")
    admin.put(f"{ADMIN}/plugin-settings/zotero", json={"endpoint": zotero.endpoint}).raise_for_status()
    project = app.core.access.add_project("books")
    for library, kind in {"books": "zotero", "own": "local"}.items():
        app.core.libraries.add(library, library.title(), kind)
        app.core.access.set_library(project.id, library)
    configure(admin, "books", "copy")
    return app


def configure(admin: TestClient, library: str, mode: str) -> None:
    values = {"address": "https://www.zotero.org/groups/7/name", "api_key": KEY, "mode": mode}
    admin.put(f"{ADMIN}/library-settings/{library}/zotero", json=values).raise_for_status()


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    ann = app.add_user("ann", "books", Right.EDIT)
    assert ann.post(f"{PLUGIN}/preparation").json() == {"libraries": ["Books"], "left_out": []}
    wait_until(lambda: len(suggest(ann, "n")) == len(BOOKS))
    return ann


def suggest(client: TestClient, text: str) -> list[Json]:
    response = client.get(f"{PLUGIN}/suggestions", params={"text": text})
    assert response.status_code == 200, response.text
    items: list[Json] = response.json()["items"]
    return items


def titles(client: TestClient, text: str) -> list[str]:
    return [item["csl"]["title"] for item in suggest(client, text)]


def test_find(ann: TestClient) -> None:
    sociology, law, about, society = (data["title"] for data in BOOKS)
    for text, expected in {
        "luhmann": [law, sociology, about],  # Names count more than titles, then newer items come first
        "LUHM soziolog": [sociology],  # Parts of words
        "luhmann 1972": [sociology],
        "recht": [law, sociology],
        "muller": [about],
        "Müller and Li": [about],
        "li": [about],
        "(Müller et al.": [about],
        "o'neill": [society],
        "luhmann weber": [],
        "uh": [],  # Short words have to be the beginning
        '" OR *': [],
        "...": [],
    }.items():
        assert titles(ann, text) == expected, text


def test_what_zotero_needs(ann: TestClient, zotero: FakeZotero) -> None:
    [item] = suggest(ann, "luhmann 1972")
    assert item["uri"] == f"http://zotero.org/groups/7/items/{item['key']}"
    assert item["key"] in zotero.library.objects["items"]
    assert (item["library"], item["library_name"]) == ("books", "Books")
    assert item["csl"] == {
        "id": item["key"],
        "type": "book",
        "title": "Rechtssoziologie",
        "issued": {"date-parts": [[1972]]},
        "author": [{"family": "Luhmann", "given": "N."}],
    }


def test_changes(app: RunningApp, ann: TestClient) -> None:
    def save(**change: Any) -> Json:
        [result] = ann.post(f"{ITEMS}/books/items", json=[change]).json()
        assert result["status"] == "saved", result
        current: Json = result["current"]
        return current

    item = save(type="book", fields={"title": "Neues"})
    wait_until(lambda: titles(ann, "neues") == ["Neues"])
    item = save(key=item["key"], version=item["version"], fields={"title": "Anderes"})
    wait_until(lambda: titles(ann, "anderes") == ["Anderes"])
    assert titles(ann, "neues") == []
    save(key=item["key"], version=item["version"], trashed=True)
    wait_until(lambda: titles(ann, "anderes") == [])
    # Zotero does not know these
    own = {"type": "book", "fields": {"title": "Eigenes"}}
    ann.post(f"{ITEMS}/own/items", json=[own]).raise_for_status()
    app.settle()
    save(type="book", fields={"title": "Zuletzt"})
    wait_until(lambda: titles(ann, "zuletzt"))
    assert titles(ann, "eigenes") == []


def test_order_follows_what_was_cited(app: RunningApp, ann: TestClient) -> None:
    law, sociology, _ = suggest(ann, "luhmann")
    use = {"library": "books", "key": sociology["key"]}
    assert ann.post(f"{PLUGIN}/uses", json=use).status_code == 204
    assert [item["key"] for item in suggest(ann, "luhmann")][:2] == [sociology["key"], law["key"]]
    assert ann.post(f"{PLUGIN}/uses", json={"library": "own", "key": "X"}).status_code == 404
    # Others have their own order
    user = app.core.access.add_user("bob", "correct horse")
    app.core.access.set_member(app.core.access.find_project("books").id, user.id, Right.VIEW)
    bob = app.login("bob")
    assert suggest(bob, "luhmann")[0]["key"] == law["key"]


def test_rights(app: RunningApp, ann: TestClient) -> None:
    other = app.add_user("carl")
    assert suggest(other, "luhmann") == []
    assert other.post(f"{PLUGIN}/uses", json={"library": "books", "key": "X"}).status_code == 404
    assert app.client.get(f"{PLUGIN}/suggestions", params={"text": "luhmann"}).status_code == 401


def test_same_publication_in_two_libraries(app: RunningApp, ann: TestClient) -> None:
    app.core.libraries.add("again", "Again", "zotero")
    app.core.access.set_library(app.core.access.find_project("books").id, "again")
    configure(app.login("admin"), "again", "copy")
    assert ann.post(f"{PLUGIN}/preparation").json()["libraries"] == ["Again", "Books"]
    wait_until(lambda: not ann.get(f"{PLUGIN}/suggestions", params={"text": "x"}).json()["unfinished"])
    assert titles(ann, "luhmann 1972") == ["Rechtssoziologie"]


def test_library_without_copy(app: RunningApp, ann: TestClient) -> None:
    configure(app.login("admin"), "books", "direct")
    assert ann.post(f"{PLUGIN}/preparation").json() == {"libraries": [], "left_out": ["Books"]}


def test_files(app: RunningApp) -> None:
    for name, start in {
        "index.html": "text/html",
        "pane.js": "text/javascript",
        "shortcuts.json": "application/json",
        "icon-32.png": "image/png",
    }.items():
        response = app.client.get(f"/word/{name}")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith(start)
        assert response.headers["cache-control"] == "no-cache"
    assert app.client.get("/word/index.py").status_code == 404
    assert app.client.get("/word/..%2Findex.py").status_code == 404
    ElementTree.fromstring(app.client.get("/word/manifest.xml").content)
