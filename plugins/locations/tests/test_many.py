import time
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

ITEMS = "/api/v1/plugins/references/libraries"
LOCATIONS = "/api/v1/plugins/locations/libraries"
SAME_AS = "http://www.w3.org/2002/07/owl#sameAs"

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", plugin_dirs=directories)
    for library, kind in (("one", "local"), ("two", "local"), ("remote", "remote")):
        app.core.libraries.add(library, library.title(), kind)
        app.core.access.set_library(app.core.access.add_project(library).id, library)
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    client = app.add_user("ann", "one", Right.EDIT)
    for library in ("two", "remote"):
        allow(app, "ann", library, Right.EDIT)
    return client


def allow(app: RunningApp, user: str, library: str, right: Right | None) -> None:
    access = app.core.access
    access.set_member(access.find_project(library).id, access.find_user(user).id, right)


def save(client: TestClient, library: str, *items: Json) -> None:
    results = client.post(f"{ITEMS}/{library}/items", json=list(items)).json()
    assert [each["status"] for each in results] == ["saved"] * len(items), results


def book(key: str, copy_of: str = "", **fields: str) -> Json:
    statements = [{"predicate": SAME_AS, "kind": "item", "object": copy_of}] if copy_of else []
    return {"key": key, "type": "book", "fields": {"title": key[0], **fields}, "statements": statements}


def change(client: TestClient, library: str, key: str, **more: Any) -> None:
    version = client.get(f"{ITEMS}/{library}/items/{key}").json()["version"]
    save(client, library, {"key": key, "version": version, **more})


def fields(client: TestClient, library: str, key: str) -> dict[str, str]:
    found: dict[str, str] = client.get(f"{ITEMS}/{library}/items/{key}").json()["fields"]
    return found


def different(client: TestClient, library: str = "one") -> set[str]:
    response = client.get(f"{ITEMS}/{library}/items", params={"among": "locations-different"})
    assert response.status_code == 200, response.text
    return {each["key"] for each in response.json()["items"]}


def total(client: TestClient, library: str = "one") -> int | None:
    found: int | None = client.get(f"{LOCATIONS}/{library}/different").json()["total"]
    return found


def run(app: RunningApp, client: TestClient, **body: Any) -> Json:
    started = client.post(f"{LOCATIONS}/one/updates", json={"libraries": ["one", "two", "remote"], **body})
    assert started.status_code == 200, started.text
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        job = client.get(f"/api/v1/jobs/{started.json()['job']}").json()
        if job["status"] in ("done", "failed", "succeeded", "completed", "error"):
            app.settle()
            result: Json = job["result"]
            assert result is not None, job
            return result
        time.sleep(0.05)
    raise AssertionError(job)


def add_examples(app: RunningApp, client: TestClient) -> None:
    """A has the same values, B a missing one, C a more complete one, D two different ones."""
    save(client, "one", book("A"), book("B", place="Reinbek"), book("C", date="1972"), book("D", series="X"), book("E"))
    save(
        client,
        "two",
        book("A2", "one/A"),
        book("B2", "one/B"),
        book("C2", "one/C", date="1972-05"),
        book("D2", "one/D", series="Y", place="Berlin"),
    )
    app.settle()


def test_list_and_number(app: RunningApp, ann: TestClient) -> None:
    save(ann, "one", book("A"))
    assert total(ann) is None, "No item has copies"
    add = book("B", place="Reinbek"), book("C", date="1972"), book("D", series="X")
    save(ann, "one", *add)
    save(ann, "two", book("B2", "one/B"), book("C2", "one/C", date="1972"), book("D2", "one/D", series="Y"))
    app.settle()
    assert different(ann) == {"B", "D"}
    assert different(ann, "two") == {"B2", "D2"}
    assert total(ann) == 2
    change(ann, "two", "B2", fields={"place": "Reinbek"})
    assert different(ann) == {"D"}, "A change in the other library counts"
    change(ann, "two", "D2", statements=[])
    assert total(ann) is not None
    assert different(ann) == set()
    change(ann, "one", "C", fields={"date": "1973"})
    assert different(ann) == {"C"}
    change(ann, "two", "C2", trashed=True)
    assert different(ann) == set()


def test_the_list_follows_decisions(app: RunningApp, ann: TestClient) -> None:
    add_examples(app, ann)
    assert different(ann) == {"B", "C", "D"}
    copies = ann.get(f"{LOCATIONS}/one/items/D/copies").json()
    body = {
        "items": [{name: each[name] for name in ("library", "key", "version")} for each in copies["items"]],
        "update": [0, 1],
        "choices": {"place": 1},
        "left": ["series"],
    }
    result = ann.post(f"{LOCATIONS}/one/items/D/update", json=body).json()
    assert different(ann) == {"B", "C"}
    ann.post(f"{LOCATIONS}/one/restoration", json={name: result[name] for name in ("former", "notes")})
    assert different(ann) == {"B", "C", "D"}


def test_only_libraries_of_the_user_count(app: RunningApp, ann: TestClient) -> None:
    add_examples(app, ann)
    bob = app.add_user("bob", "one", Right.EDIT)
    assert different(ann) == {"B", "C", "D"}
    assert different(bob) == set()
    assert total(bob) is None
    summary = bob.post(f"{LOCATIONS}/one/differences", json={"items": ["B"]}).json()
    assert summary == {"items": [], "libraries": []}
    allow(app, "bob", "two", Right.VIEW)
    assert different(bob) == {"B", "C", "D"}


def test_summary(app: RunningApp, ann: TestClient) -> None:
    add_examples(app, ann)
    allow(app, "ann", "two", Right.VIEW)
    found = ann.post(f"{LOCATIONS}/one/differences", json={"items": ["A", "B", "C", "D", "E"]}).json()
    assert sorted(found["items"], key=str) == sorted(
        [
            {"clear": ["two"], "complete": [], "is_open": False},
            {"clear": [], "complete": ["one"], "is_open": False},
            {"clear": ["one"], "complete": [], "is_open": True},
        ],
        key=str,
    )
    assert [(each["id"], each["can_edit"]) for each in found["libraries"]] == [("one", True), ("two", False)]


def test_update(app: RunningApp, ann: TestClient) -> None:
    add_examples(app, ann)
    result = run(app, ann, items=["A", "B", "C", "D"])
    assert result == {"items": 2, "problems": [], "more_problems": 0}
    assert fields(ann, "two", "B2")["place"] == "Reinbek"
    assert fields(ann, "one", "D") == {"title": "D", "series": "X", "place": "Berlin"}
    assert fields(ann, "one", "C")["date"] == "1972"
    assert different(ann) == {"C", "D"}
    assert run(app, ann, items=["C"], complete=True)["items"] == 1
    assert fields(ann, "one", "C")["date"] == "1972-05"
    change(ann, "one", "B", fields={"place": "Hamburg"})
    app.settle()
    assert run(app, ann, items=["B"], libraries=["one"])["items"] == 0, "Only this library may change"
    assert run(app, ann, items=["B"])["items"] == 1
    assert fields(ann, "two", "B2")["place"] == "Hamburg", "It is known to be newer"


def test_update_without_rights(app: RunningApp, ann: TestClient) -> None:
    add_examples(app, ann)
    allow(app, "ann", "two", Right.VIEW)
    assert run(app, ann, items=["B", "D"])["items"] == 1
    assert "place" not in fields(ann, "two", "B2")
    assert fields(ann, "one", "D")["place"] == "Berlin"


def test_a_library_of_another_system(app: RunningApp, ann: TestClient) -> None:
    save(ann, "one", book("A", publisher="Rowohlt"))
    save(ann, "remote", book("A2", "one/A"))
    app.settle()
    assert different(ann, "remote") == {"A2"}
    assert run(app, ann, items=["A"])["items"] == 1
    assert fields(ann, "remote", "A2")["publisher"] == "Rowohlt"
    assert different(ann, "remote") == set()


def test_a_deleted_library(app: RunningApp, ann: TestClient) -> None:
    add_examples(app, ann)
    assert different(ann) == {"B", "C", "D"}
    app.core.libraries.delete("two")
    app.settle()
    assert different(ann) == set()
