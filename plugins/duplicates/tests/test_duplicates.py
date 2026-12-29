from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.plugin_api import LibraryContent, LibraryStore, ServiceUnavailable, User
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

ITEMS = "/api/v1/plugins/references/libraries"
DUPLICATES = "/api/v1/plugins/duplicates/libraries"
OWL = "http://www.w3.org/2002/07/owl#"
ISBN = "9783161484100"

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
    for library in ("second", "remote"):
        allow(app, library, Right.EDIT)
    return client


def allow(app: RunningApp, library: str, right: Right) -> None:
    access = app.core.access
    access.set_member(access.find_project(library).id, access.find_user("ann").id, right)


def book(key: str, title: str = "Rechtssoziologie", author: str = "Luhmann", year: str = "1972", **more: Any) -> Json:
    fields = {"title": title, "date": year, **more.pop("fields", {})}
    creators = [{"role": "author", "family": author, "given": "N."}]
    return {"key": key, "type": "book", "fields": fields, "creators": creators, **more}


def relation(name: str, *objects: str) -> Json:
    return {"statements": [{"predicate": OWL + name, "kind": "item", "object": each} for each in objects]}


def save(client: TestClient, library: str, *items: Json) -> None:
    response = client.post(f"{ITEMS}/{library}/items", json=list(items))
    assert [result["status"] for result in response.json()] == ["saved"] * len(items), response.text


def find(client: TestClient, library: str, key: str) -> Json:
    response = client.get(f"{DUPLICATES}/{library}/items/{key}/duplicates")
    assert response.status_code == 200, response.text
    result: Json = response.json()
    return result


def groups(client: TestClient, library: str, key: str) -> dict[str, str]:
    entries = find(client, library, key)["entries"]
    return {f"{each['item']['library']}/{each['item']['key']}": each["group"] for each in entries}


def mark(client: TestClient, library: str, key: str, *others: str, are_different: bool = True) -> int:
    items = [dict(zip(("library", "key"), each.split("/"), strict=True)) for each in others]
    body = {"items": items, "are_different": are_different}
    return client.post(f"{DUPLICATES}/{library}/items/{key}/difference", json=body).status_code


def statements(client: TestClient, library: str, key: str) -> list[tuple[str, str]]:
    item = client.get(f"{ITEMS}/{library}/items/{key}").json()
    return [(each["predicate"].removeprefix(OWL), each["object"]) for each in item["statements"]]


@pytest.mark.parametrize("library", ["local", "remote"])
def test_groups_and_reasons(ann: TestClient, library: str) -> None:
    # Libraries of the simulated system have no field for the ISBN
    isbn: Json = {"fields": {"ISBN": ISBN}} if library == "local" else {}
    save(ann, library, book("A", **isbn))
    save(
        ann,
        library,
        book("SAME", "Rechtssoziologie. Bd. 1 und 2"),
        book("ISBN", "Rechtssoziologie", "Other", "1980", **isbn),
        book("NOYEAR", year=""),
        book("TYPO", "Rechtsoziologie"),
        book("LATER", year="1987"),
        book("OTHER", "Grundrechte als Institution"),
        book("TRASHED", trashed=True),
        {"key": "NOTE", "type": "note", "parent": "A", "fields": {"note": "Rechtssoziologie"}},
    )
    found = find(ann, library, "A")
    assert [(each["item"]["key"], each["group"], each["reason"], each["kind"]) for each in found["entries"]] == [
        ("SAME", "probable", "title", ""),
        *([("ISBN", "probable", "identifier", "isbn")] if isbn else []),
        ("TYPO", "possible", "almost_same_title", ""),
        ("NOYEAR", "possible", "no_year", ""),
        ("LATER", "other_edition", "other_year", ""),
    ]
    assert found["entries"][0]["item"]["library_name"] == library.title()
    assert (found["silent"], found["not_searched"], found["more"]) == ([], [], False)
    assert find(ann, library, "NOTE")["entries"] == find(ann, library, "TRASHED")["entries"] == []
    assert ann.get(f"{DUPLICATES}/{library}/items/GONE/duplicates").status_code == 404


def test_all_libraries_and_later_changes(app: RunningApp, ann: TestClient) -> None:
    save(ann, "local", book("A"))
    assert groups(ann, "local", "A") == {}
    save(ann, "local", book("B"))
    save(ann, "second", book("C"))
    save(ann, "remote", book("D"))
    allow(app, "second", Right.VIEW)
    entries = find(ann, "local", "A")["entries"]
    assert [(each["item"]["library_name"], each["can_edit"]) for each in entries] == [
        ("Local", True),
        ("Remote", True),
        ("Second", False),
    ]
    assert list(groups(ann, "remote", "D")) == ["local/A", "local/B", "second/C"]
    version = ann.get(f"{ITEMS}/local/items/B").json()["version"]
    ann.post(f"{ITEMS}/local/items", json=[{"key": "B", "version": version, "trashed": True}])
    assert list(groups(ann, "local", "A")) == ["remote/D", "second/C"]


def test_libraries_that_the_user_cannot_open(app: RunningApp, ann: TestClient) -> None:
    bob = app.add_user("bob", "secret", Right.EDIT)
    save(bob, "secret", book("S"))
    save(ann, "local", book("A"))
    assert "secret" not in str(find(ann, "local", "A")).lower()
    assert ann.get(f"{DUPLICATES}/secret/items/S/duplicates").status_code == 404
    assert mark(ann, "local", "A", "secret/S") == 404


def test_libraries_of_plugins(app: RunningApp) -> None:
    app.core.libraries.add("hidden", "Hidden", admin_only=True)
    admin = app.add_user("root", "local", Right.EDIT)
    access = app.core.access
    access.update_user(access.find_user("root").id, "Root", "", is_admin=True)
    save(admin, "local", book("A"))
    save(admin, "hidden", book("H"))
    assert groups(admin, "local", "A") == {}
    assert groups(admin, "hidden", "H") == {"local/A": "probable"}


def test_items_that_are_linked_already(ann: TestClient) -> None:
    save(ann, "local", book("A"))
    save(ann, "second", book("B", **relation("sameAs", "local/A")), book("C", **relation("sameAs", "local/A")))
    save(ann, "remote", book("D"))
    assert groups(ann, "local", "A") == {"remote/D": "probable", "second/B": "linked", "second/C": "linked"}
    # Two copies in the same library can be merged, whatever connects them
    assert groups(ann, "second", "B") == {"second/C": "probable", "local/A": "linked", "remote/D": "probable"}


def test_not_the_same(ann: TestClient) -> None:
    save(ann, "local", book("A", **relation("sameAs", "remote/X")), book("B"))
    save(ann, "second", book("C"))
    assert mark(ann, "local", "A", "local/B", "second/C") == 204
    assert mark(ann, "local", "A", "local/B") == 204
    assert statements(ann, "local", "A") == [
        ("sameAs", "remote/X"),
        ("differentFrom", "second/C"),
        ("differentFrom", "B"),
    ]
    assert groups(ann, "local", "A") == {"local/B": "different", "second/C": "different"}
    assert groups(ann, "local", "B") == {"local/A": "different", "second/C": "probable"}
    # It can be taken back at both ends
    assert mark(ann, "local", "B", "local/A", are_different=False) == 204
    assert groups(ann, "local", "A") == {"local/B": "probable", "second/C": "different"}
    assert mark(ann, "local", "A", "local/GONE") == 404


def test_not_the_same_without_the_right_to_change_both(app: RunningApp, ann: TestClient) -> None:
    save(ann, "second", book("A"))
    save(ann, "local", book("B"))
    save(ann, "remote", book("C"))
    allow(app, "second", Right.VIEW)
    assert mark(ann, "second", "A", "local/B") == 204
    assert statements(ann, "local", "B") == [("differentFrom", "second/A")]
    assert groups(ann, "second", "A") == {"local/B": "different", "remote/C": "probable"}

    allow(app, "remote", Right.VIEW)
    entries = {each["item"]["library"]: each["can_mark"] for each in find(ann, "second", "A")["entries"]}
    assert entries == {"local": True, "remote": False}
    assert mark(ann, "second", "A", "local/B", "remote/C") == 403
    allow(app, "remote", Right.EDIT)
    save(ann, "remote", book("D", **relation("differentFrom", "local/B")))
    allow(app, "remote", Right.VIEW)
    assert mark(ann, "local", "B", "remote/D", are_different=False) == 403


def test_a_library_that_does_not_answer(app: RunningApp, ann: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    save(ann, "local", book("A"))
    save(ann, "second", book("B"))
    store = app.core.services.one(LibraryStore)
    open_library = store.open

    def refuse(library_id: str, user: User | None) -> LibraryContent:
        if library_id == "remote":
            raise ServiceUnavailable("No answer")
        return open_library(library_id, user)

    monkeypatch.setattr(store, "open", refuse)
    found = find(ann, "local", "A")
    assert [each["item"]["key"] for each in found["entries"]] == ["B"]
    assert found["silent"] == ["Remote"]


def test_a_library_without_a_copy(app: RunningApp, ann: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    save(ann, "local", book("A"))
    save(ann, "second", book("B"))
    content = type(app.core.services.one(LibraryStore).open("local", None))
    monkeypatch.setattr(content, "can_read_all", lambda self: self._library_id != "second")
    found = find(ann, "local", "A")
    assert (found["entries"], found["not_searched"]) == ([], ["Second"])
    # The item itself can be in such a library
    assert [each["item"]["key"] for each in find(ann, "second", "B")["entries"]] == ["A"]


def test_very_many(ann: TestClient) -> None:
    save(ann, "local", *(book(f"I{number}") for number in range(120)))
    found = find(ann, "local", "I0")
    assert (len(found["entries"]), found["more"]) == (100, True)


def overview(client: TestClient, library: str, **more: str) -> tuple[int | None, set[str]]:
    """The number in the sidebar, and what the table shows."""
    total: int | None = client.get(f"{DUPLICATES}/{library}/duplicates").json()["total"]
    response = client.get(f"{ITEMS}/{library}/items", params={"among": "duplicates", **more})
    assert response.status_code == 200, response.text
    return total, {row["key"] for row in response.json()["items"]}


@pytest.mark.parametrize("library", ["local", "remote"])
def test_all_duplicates_of_a_library(ann: TestClient, library: str) -> None:
    assert overview(ann, library) == (0, set())
    save(ann, library, book("A"), book("B", "Rechtssoziolgie"), book("C", year="1999"), book("D", "Something else"))
    save(ann, "second", book("E", "Something else"))
    assert overview(ann, library) == (2, {"A", "B"})

    # It follows the changes
    save(ann, library, book("F", "Something else"), book("G", "The third thing", "Weber"))
    assert overview(ann, library) == (4, {"A", "B", "D", "F"})
    assert overview(ann, library, search="something") == (4, {"D", "F"})
    found = ann.get(f"{ITEMS}/{library}/items/F").json()
    save(ann, library, {"key": "F", "version": found["version"], "trashed": True})
    assert overview(ann, library) == (2, {"A", "B"})


def test_marked_items_are_not_in_the_overview(ann: TestClient) -> None:
    save(ann, "local", book("A"), book("B"), book("C"))
    assert overview(ann, "local") == (3, {"A", "B", "C"})
    decision = {"items": [{"library": "local", "key": "B"}, {"library": "local", "key": "C"}], "are_different": True}
    assert ann.post(f"{DUPLICATES}/local/items/A/difference", json=decision).status_code == 204
    assert overview(ann, "local") == (2, {"B", "C"})
    taken_back = {**decision, "are_different": False}
    assert ann.post(f"{DUPLICATES}/local/items/A/difference", json=taken_back).status_code == 204
    assert overview(ann, "local") == (3, {"A", "B", "C"})


def test_no_overview_without_a_copy(ann: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(LibraryContent, "can_read_all", lambda content: False)
    assert ann.get(f"{DUPLICATES}/local/duplicates").json() == {"total": None}


def test_an_unknown_set_of_items(ann: TestClient) -> None:
    response = ann.get(f"{ITEMS}/local/items", params={"among": "nonsense"})
    assert response.status_code == 400, response.text
