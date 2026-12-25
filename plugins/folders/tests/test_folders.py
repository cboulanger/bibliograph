from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from fastapi.testclient import TestClient

from conftest import StartApp

BASE = "/api/v1/plugins/folders/libraries/books"
ITEMS = "/api/v1/plugins/references/libraries/books/items"


@pytest.fixture(params=["local", "remote"])
def ann(request: pytest.FixtureRequest, start_app: StartApp) -> TestClient:
    """An editor of a library of our own, or of one in a (simulated) other system."""
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", plugin_dirs=directories)
    app.core.libraries.add("books", "Books", request.param)
    app.core.access.set_library(app.core.access.add_project("books").id, "books")
    return app.add_user("ann", "books", Right.EDIT)


def save(client: TestClient, *changes: dict[str, Any]) -> list[dict[str, Any]]:
    response = client.post(f"{BASE}/folders", json=list(changes))
    assert response.status_code == 200, response.text
    results: list[dict[str, Any]] = response.json()
    return results


def test_folders(ann: TestClient) -> None:
    results = save(ann, {"key": "A", "name": "Zoo"}, {"key": "B", "name": "Inside", "parent": "A"}, {"name": "äther"})
    assert [result["status"] for result in results] == ["saved"] * 3
    assert [folder["name"] for folder in ann.get(f"{BASE}/folders").json()] == ["äther", "Inside", "Zoo"]

    a, b = (result["current"] for result in results[:2])
    invalid = [
        {"key": "A", "version": a["version"], "parent": "B"},
        {"key": "B", "version": b["version"], "parent": "UNKNOWN"},
        {"name": " "},
    ]
    assert [result["status"] for result in save(ann, *invalid)] == ["invalid"] * 3

    [renamed] = save(ann, {"key": "B", "version": b["version"], "name": "Renamed"})
    assert renamed["current"]["parent"] == "A"
    [outdated] = save(ann, {"key": "B", "version": b["version"], "name": "Other"})
    assert (outdated["status"], outdated["current"]["name"]) == ("conflict", "Renamed")
    [moved] = save(ann, {"key": "B", "version": renamed["current"]["version"], "parent": None})
    assert moved["current"]["parent"] is None


def test_deleting_a_folder_keeps_the_items(ann: TestClient) -> None:
    results = save(ann, {"key": "A", "name": "A"}, {"key": "B", "name": "B", "parent": "A"})
    ann.post(ITEMS, json=[{"key": "ITEM", "type": "book", "folders": ["B"]}])
    ann.post(f"{BASE}/deleted-folders", json={"A": results[0]["current"]["version"]})
    assert ann.get(f"{BASE}/folders").json() == []
    assert ann.get(f"{ITEMS}/ITEM").json()["folders"] == []
    assert ann.get(ITEMS).json()["total"] == 1


def test_membership(ann: TestClient) -> None:
    save(ann, {"key": "A", "name": "A"}, {"key": "B", "name": "B"})
    ann.post(ITEMS, json=[{"key": key, "type": "book", "folders": ["A"]} for key in ("ONE", "TWO")])
    body = {"items": ["ONE", "GONE"], "add": ["B"], "remove": ["A"]}
    [result] = ann.post(f"{BASE}/membership", json=body).json()
    assert result["current"]["folders"] == ["B"]
    found = {
        folder: [item["key"] for item in ann.get(ITEMS, params={"folder": folder}).json()["items"]] for folder in "AB"
    }
    assert found == {"A": ["TWO"], "B": ["ONE"]}


def test_counts(ann: TestClient) -> None:
    save(ann, {"key": "A", "name": "A"}, {"key": "B", "name": "B", "parent": "A"}, {"key": "C", "name": "Empty"})
    items: list[dict[str, Any]] = [
        {"key": "ONE", "type": "book", "folders": ["A", "B"]},
        {"key": "TWO", "type": "book", "folders": ["B"]},
        {"key": "GONE", "type": "book", "folders": ["B"], "trashed": True},
        {"key": "NOTE", "type": "note", "parent": "ONE", "fields": {"note": "Not counted"}},
        {"key": "NONE", "type": "book"},
    ]
    results = ann.post(ITEMS, json=items).json()
    assert [result["status"] for result in results] == ["saved"] * len(items)
    assert ann.get(f"{BASE}/counts").json() == {"total": 3, "folders": {"A": 1, "B": 2}}
