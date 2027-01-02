"""Who has created and changed items."""

from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.library_api import Contribution, ItemChange, LibraryStore, OriginalItem
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

ITEMS = "/api/v1/plugins/references/libraries/books/items"
SETTINGS = "/api/v1/plugins/access_admin/plugin-settings/references"

Json = dict[str, Any]


@pytest.fixture(params=["local", "remote"])
def app(request: pytest.FixtureRequest, start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", "access_admin", plugin_dirs=directories)
    app.core.libraries.add("books", "Books", request.param)
    app.core.access.set_library(app.core.access.add_project("books").id, "books")
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    return app.add_user("ann", "books", Right.EDIT)


def save(client: TestClient, **change: Any) -> Json:
    [result] = client.post(ITEMS, json=[{"type": "book", **change}]).json()
    assert result["status"] == "saved", result
    item: Json = result["current"]
    return item


def people(client: TestClient, key: str) -> list[tuple[str, bool, bool]]:
    """Names, and whether they have created and changed the item."""
    found = client.get(f"{ITEMS}/{key}/people").json()
    return [(each["name"], each["created"] is not None, each["modified"] is not None) for each in found]


def contributions(app: RunningApp, key: str) -> list[Contribution]:
    return app.core.services.one(LibraryStore).open("books", None).contributions([key]).get(key, [])


def test_one_entry_for_each_user(app: RunningApp, ann: TestClient) -> None:
    ben = app.add_user("ben", "books", Right.EDIT)
    item = save(ann, fields={"title": "One"})
    key = item["key"]
    assert people(ann, key) == [("ann", True, False)]
    assert ann.get(f"{ITEMS}/{key}/people").json()[0]["created"] == item["created"]
    for number, client in enumerate((ben, ann, ben, ben)):
        item = save(client, key=key, version=item["version"], fields={"title": f"Title {number}"})
    assert sorted(people(ann, key)) == [("ann", True, True), ("ben", False, True)]
    assert len(contributions(app, key)) == 3
    assert max(each.time for each in contributions(app, key)) == item["modified"]
    # Nothing has changed
    before = contributions(app, key)
    eve = app.add_user("eve", "books", Right.EDIT)
    save(eve, key=key, version=item["version"], fields={"title": "Title 3"})
    [refused] = eve.post(ITEMS, json=[{"key": key, "version": 1, "fields": {"title": "Late"}}]).json()
    assert refused["status"] == "conflict"
    assert contributions(app, key) == before

    app.core.access.delete_user(app.core.access.find_user("ben").id)
    assert sorted(people(ann, key)) == [("", False, True), ("ann", True, True)]


def test_files(app: RunningApp, ann: TestClient) -> None:
    ben = app.add_user("ben", "books", Right.EDIT)
    parent = save(ann, fields={"title": "One"})["key"]
    key = ann.post(f"{ITEMS}/{parent}/files", params={"name": "a.txt"}, content=b"text").json()["key"]
    assert people(ann, key) == [("ann", True, False)]
    seen = ben.get(f"{ITEMS}/{key}/file").headers["ETag"].strip('"')
    response = ben.put(f"{ITEMS}/{key}/file", params={"seen": seen}, content=b"other")
    assert response.status_code == 200, response.text
    assert people(ann, key) == [("ann", True, False), ("ben", False, True)]
    assert people(ann, parent) == [("ann", True, False)]


def test_deleted_items_leave_nothing(app: RunningApp, ann: TestClient) -> None:
    item = save(ann, key="ITEM2222", fields={"title": "One"})
    ann.post(f"{ITEMS.removesuffix('items')}deleted-items", json={"ITEM2222": item["version"]})
    assert contributions(app, "ITEM2222") == []
    ben = app.add_user("ben", "books", Right.EDIT)
    save(ben, key="ITEM2222", fields={"title": "Two"})
    assert people(ann, "ITEM2222") == [("ben", True, False)]


def test_only_members_see_it(app: RunningApp, ann: TestClient) -> None:
    item = save(ann, fields={"title": "One"})
    assert people(app.add_user("vera", "books", Right.VIEW), item["key"]) == [("ann", True, False)]
    assert app.add_user("eve").get(f"{ITEMS}/{item['key']}/people").status_code == 404
    assert app.client.get(f"{ITEMS}/{item['key']}/people").status_code == 401
    assert "ann" not in str(ann.get(f"{ITEMS}/{item['key']}").json())


def test_switching_it_off(app: RunningApp, ann: TestClient) -> None:
    key = save(ann, fields={"title": "One"})["key"]
    root = app.login("admin")
    assert root.put(SETTINGS, json={"people": "keep"}).status_code < 300
    other = save(ann, fields={"title": "Two"})["key"]
    assert (people(ann, key), people(ann, other)) == ([("ann", True, False)], [])
    assert root.put(SETTINGS, json={"people": "delete"}).status_code < 300
    assert people(ann, key) == []
    assert root.put(SETTINGS, json={"people": "record"}).status_code < 300
    save(ann, key=key, version=ann.get(f"{ITEMS}/{key}").json()["version"], fields={"title": "New"})
    assert people(ann, key) == [("ann", False, True)]


def test_a_whole_library(start_app: StartApp) -> None:
    app = start_app()
    app.core.libraries.add("books", "Books")
    user = app.core.access.add_user("ann", "long password")
    content = ItemChange(key="BOOK", type="book", fields={"title": "One"})
    item = OriginalItem(content, "2009-06-10T18:52:08Z", "2009-06-10T18:52:08Z")
    app.core.services.one(LibraryStore).fill("books", [], [item], user=user)
    [found] = contributions(app, "BOOK")
    assert (found.person, found.action) == (user.id, "created") and found.time > "2026", "The time of the import"
