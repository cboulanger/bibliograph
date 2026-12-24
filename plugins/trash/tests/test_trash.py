from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

ITEMS = "/api/v1/plugins/references/libraries/books/items"
TRASH = "/api/v1/plugins/trash/libraries/books"


@pytest.fixture(params=["local", "remote"])
def app(request: pytest.FixtureRequest, start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", plugin_dirs=directories)
    app.core.libraries.add("books", "Books", request.param)
    app.core.access.set_library(app.core.access.add_project("books").id, "books")
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    ann = app.add_user("ann", "books", Right.EDIT)
    changes: list[dict[str, Any]] = [{"key": key, "type": "book", "fields": {"title": key}} for key in "ABCDE"]
    changes.append({"key": "NOTE", "type": "note", "parent": "A", "fields": {"note": "x"}})
    ann.post(ITEMS, json=changes)
    return ann


def titles(client: TestClient, trashed: bool = False) -> str:
    items = client.get(ITEMS, params={"trashed": trashed, "sort": "title"}).json()["items"]
    return "".join(item["title"] for item in items)


def move(client: TestClient, items: str, trashed: bool) -> list[str]:
    response = client.post(f"{TRASH}/trash", json={"items": list(items), "trashed": trashed})
    assert response.status_code == 200, response.text
    return [result["status"] for result in response.json()]


def test_trash(app: RunningApp, ann: TestClient) -> None:
    assert move(ann, "ABCX", True) == ["saved"] * 3
    assert (titles(ann), titles(ann, trashed=True)) == ("DE", "ABC")
    assert ann.get(f"{TRASH}/trash").json() == {"total": 3}
    move(ann, "B", False)
    assert (titles(ann), titles(ann, trashed=True)) == ("BDE", "AC")

    bob = app.add_user("bob", "books", Right.VIEW)
    assert bob.post(f"{TRASH}/emptied-trash").status_code == 403
    assert ann.post(f"{TRASH}/emptied-trash").json() == {"deleted": 2, "kept": 0}
    assert (titles(ann), titles(ann, trashed=True)) == ("BDE", "")
    assert ann.get(f"{ITEMS}/NOTE").status_code == 404
