from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

ITEMS = "/api/v1/plugins/references/libraries"
FOLDERS = "/api/v1/plugins/folders/libraries"
LOCATIONS = "/api/v1/plugins/locations/libraries"
SAME_AS = "http://www.w3.org/2002/07/owl#sameAs"
RELATED = "http://purl.org/dc/elements/1.1/relation"

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", plugin_dirs=directories)
    for library, kind in (("local", "local"), ("second", "local"), ("remote", "remote"), ("secret", "local")):
        app.core.libraries.add(library, library.title(), kind)
        app.core.access.set_library(app.core.access.add_project(library).id, library)
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    client = app.add_user("ann", "local", Right.EDIT)
    access = app.core.access
    for library in ("second", "remote"):
        access.set_member(access.find_project(library).id, access.find_user("ann").id, Right.EDIT)
    return client


def item(key: str, *same: str, **more: Any) -> Json:
    statements = [{"predicate": SAME_AS, "kind": "item", "object": each} for each in same]
    return {"key": key, "type": "book", "fields": {"title": "One"}, "statements": statements, **more}


def save(client: TestClient, library: str, *items: Json) -> None:
    response = client.post(f"{ITEMS}/{library}/items", json=list(items))
    assert [result["status"] for result in response.json()] == ["saved"] * len(items), response.text


def add_folder(client: TestClient, library: str, name: str, parent: str | None = None) -> str:
    [result] = client.post(f"{FOLDERS}/{library}/folders", json=[{"name": name, "parent": parent}]).json()
    key: str = result["key"]
    return key


def find(client: TestClient, library: str, key: str) -> Json:
    response = client.get(f"{LOCATIONS}/{library}/items/{key}/locations")
    assert response.status_code == 200, response.text
    result: Json = response.json()
    return result


def places(found: Json) -> list[tuple[str, str, str]]:
    return [(each["item"]["library"], each["link"], each["through"]) for each in found["entries"]]


@pytest.mark.parametrize("library", ["local", "remote"])
def test_folders(ann: TestClient, library: str) -> None:
    teaching = add_folder(ann, library, "Teaching")
    week = add_folder(ann, library, "Week 5", add_folder(ann, library, "Winter term", teaching))
    archive = add_folder(ann, library, "Archive")
    save(ann, library, item("A", folders=[week, archive]), item("B"))
    [entry] = find(ann, library, "A")["entries"]
    names = [[part["name"] for part in path] for path in entry["folders"]]
    assert names == [["Archive"], ["Teaching", "Winter term", "Week 5"]]
    assert entry["folders"][1][-1]["key"] == week
    assert (entry["item"]["library_name"], entry["link"]) == (library.title(), "own")
    assert find(ann, library, "B")["entries"][0]["folders"] == []
    assert ann.get(f"{LOCATIONS}/{library}/items/GONE/locations").status_code == 404


def test_copies_in_both_directions_and_through_others(ann: TestClient) -> None:
    folder = add_folder(ann, "remote", "Reading list")
    save(ann, "local", item("A"))
    save(ann, "remote", item("B", "local/A", folders=[folder]))
    save(ann, "second", item("C", "remote/B"))
    found = find(ann, "local", "A")
    assert places(found) == [("local", "own", ""), ("remote", "incoming", ""), ("second", "through", "Remote")]
    assert found["entries"][1]["folders"][0][0]["name"] == "Reading list"
    assert places(find(ann, "remote", "B")) == [
        ("remote", "own", ""),
        ("local", "outgoing", ""),
        ("second", "incoming", ""),
    ]
    assert places(find(ann, "second", "C")) == [
        ("second", "own", ""),
        ("local", "through", "Remote"),
        ("remote", "outgoing", ""),
    ]


def test_only_this_relation_counts(ann: TestClient) -> None:
    related = {"predicate": RELATED, "kind": "item", "object": "A"}
    about_another = {"subject": "https://example.org/x", "predicate": SAME_AS, "kind": "item", "object": "A"}
    save(ann, "local", item("A"), item("B", statements=[related, about_another]), item("C", "A"), item("D", "local/A"))
    assert [each["item"]["key"] for each in find(ann, "local", "A")["entries"]] == ["A", "C", "D"]


def test_a_circle_ends(ann: TestClient) -> None:
    save(ann, "local", item("A", "second/B"))
    save(ann, "second", item("B", "local/A"))
    assert places(find(ann, "local", "A")) == [("local", "own", ""), ("second", "outgoing", "")]


def test_libraries_that_the_user_cannot_open(app: RunningApp, ann: TestClient) -> None:
    bob = app.add_user("bob", "secret", Right.EDIT)
    save(bob, "secret", item("S", "local/A"))
    save(ann, "local", item("A", "secret/S"))
    save(ann, "second", item("B", "secret/S"))
    for library, key in (("local", "A"), ("second", "B")):
        found = find(ann, library, key)
        assert places(found) == [(library, "own", "")], "Neither the item nor what it connects"
        assert "secret" not in str(found).lower()
    assert ann.get(f"{LOCATIONS}/secret/items/S/locations").status_code == 404


def test_deleted_trashed_and_outside(ann: TestClient) -> None:
    folder = add_folder(ann, "second", "Folder")
    address = "http://zotero.org/groups/1/items/ABCD2345"
    outside = {"predicate": SAME_AS, "kind": "iri", "object": address}
    same = item("A", "second/B", "second/GONE")["statements"]
    save(ann, "second", item("B", folders=[folder], trashed=True))
    save(ann, "local", item("A", statements=[*same, outside]), item("C", "A"))
    found = find(ann, "local", "A")
    states = {each["item"]["key"]: (each["item"]["state"], each["folders"]) for each in found["entries"]}
    assert states == {"A": ("known", []), "B": ("trashed", []), "GONE": ("missing", []), "C": ("known", [])}
    assert found["outside"] == [address]
    assert "GONE" not in str(find(ann, "local", "C")), "This item could not correct it"


def test_copies_of_a_deleted_item(ann: TestClient) -> None:
    save(ann, "local", item("B", "second/GONE"))
    save(ann, "remote", item("C", "second/GONE"))
    found = find(ann, "local", "B")
    assert places(found) == [("local", "own", ""), ("remote", "through", "Second"), ("second", "outgoing", "")]


def test_very_many(ann: TestClient) -> None:
    save(ann, "local", item("A"), *(item(f"I{number}", "A") for number in range(120)))
    found = find(ann, "local", "A")
    assert (len(found["entries"]), found["more"]) == (100, True)


def test_a_library_that_does_not_answer(app: RunningApp, ann: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from bibliograph.plugin_api import LibraryContent, LibraryStore, ServiceUnavailable, User

    save(ann, "local", item("A"))
    save(ann, "second", item("B", "local/A"))
    store = app.core.services.one(LibraryStore)
    open_library = store.open

    def refuse(library_id: str, user: User | None) -> LibraryContent:
        if library_id == "remote":
            raise ServiceUnavailable("No answer")
        return open_library(library_id, user)

    monkeypatch.setattr(store, "open", refuse)
    found = find(ann, "local", "A")
    assert places(found) == [("local", "own", ""), ("second", "incoming", "")]
    assert found["silent"] == ["Remote"]
