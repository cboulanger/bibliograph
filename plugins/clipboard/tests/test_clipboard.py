import asyncio
import time
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.library_api import LibraryStore
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

REFERENCES = "/api/v1/plugins/references/libraries"
COPIES = "/api/v1/plugins/clipboard/libraries"
PID = "urn:uuid:1"
SAME_AS = "http://www.w3.org/2002/07/owl#sameAs"

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", plugin_dirs=directories)
    project = app.core.access.add_project("books")
    for library, kind in (("local", "local"), ("second", "local"), ("remote", "remote")):
        app.core.libraries.add(library, library, kind)
        app.core.access.set_library(project.id, library)
    app.core.libraries.add("other", "Other")
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    user = app.core.access.add_user("ann", "correct horse")
    app.core.access.set_member(app.core.access.find_project("books").id, user.id, Right.EDIT)
    return app.login("ann")


def copy(app: RunningApp, client: TestClient, source: str, target: str, **more: Any) -> Json:
    response = client.post(f"{COPIES}/{target}/copies", json={"library": source, **more})
    assert response.status_code == 200, response.text
    store = app.core.jobs.manager.store
    for _ in range(200):
        job = store.get(response.json()["job"])
        assert job is not None
        if job.finished:
            assert isinstance(job.result, dict), job.error
            return job.result
        time.sleep(0.02)
    raise TimeoutError


def items(client: TestClient, library: str) -> list[Json]:
    rows = client.get(f"{REFERENCES}/{library}/items", params={"sort": "title"}).json()["items"]
    return [client.get(f"{REFERENCES}/{library}/items/{row['key']}").json() for row in rows]


@pytest.mark.parametrize(("source", "target"), [("local", "second"), ("local", "remote"), ("remote", "local")])
def test_copy_to_another_library(app: RunningApp, ann: TestClient, source: str, target: str) -> None:
    creators = [
        {"role": "author", "family": "Smith", "given": "J.", "pids": [PID]},
        {"role": "editor", "family": "Bank"},
    ]
    book = {"key": "BOOK", "type": "book", "fields": {"title": "A", "publisher": "Reclam"}, "creators": creators}
    note = {"type": "note", "parent": "BOOK", "fields": {"note": "Text"}}
    ann.post(f"{REFERENCES}/{source}/items", json=[{**book, "tags": ["x"]}, note])
    ann.put(f"{REFERENCES}/{source}/entities", json={"pid": PID, "kind": "person", "name": "Smith, Jane"})
    ann.post(f"/api/v1/plugins/folders/libraries/{target}/folders", json=[{"key": "F", "name": "F"}])

    result = copy(app, ann, source, target, items=["BOOK", "GONE"], folder="F")
    assert result == {"library": target, "copied": 1, "problems": [], "more_problems": 0}
    [copied] = items(ann, target)
    assert copied["fields"] == {"title": "A", "publisher": "Reclam"}
    assert [(each["family"], each["given"], each["name"]) for each in copied["creators"]] == [
        ("Smith", "J.", "Smith, Jane"),
        ("Bank", None, "Bank"),
    ]
    assert (copied["tags"], copied["folders"]) == (["x"], ["F"])
    children = ann.get(f"{REFERENCES}/{target}/items", params={"parent": copied["key"]}).json()
    assert children["total"] == 1
    [same] = copied["statements"]
    assert (same["predicate"], same["kind"], same["object"]) == (SAME_AS, "item", f"{source}/BOOK")
    [original] = items(ann, source)
    assert [(each["predicate"], each["object"]) for each in original["statements"]] == [
        (SAME_AS, f"{target}/{copied['key']}")
    ], "Both point to each other"
    [note] = [ann.get(f"{REFERENCES}/{target}/items/{row['key']}").json() for row in children["items"]]
    assert note["statements"] == [], "The relation of the item is enough"


def attach(client: TestClient, library: str, item: str) -> str:
    response = client.post(f"{REFERENCES}/{library}/items/{item}/files", params={"name": "a.txt"}, content=b"text")
    key: str = response.json()["key"]
    return key


@pytest.mark.parametrize(("source", "target"), [("local", "second"), ("local", "remote"), ("remote", "local")])
def test_files_are_copied(app: RunningApp, ann: TestClient, source: str, target: str) -> None:
    ann.post(f"{REFERENCES}/{source}/items", json=[{"key": "BOOK", "type": "book", "fields": {"title": "A"}}])
    key = attach(ann, source, "BOOK")
    version = ann.get(f"{REFERENCES}/{source}/items/{key}").json()["version"]
    change = {"key": key, "version": version, "fields": {"title": "Appendix"}, "tags": ["x"]}
    assert ann.post(f"{REFERENCES}/{source}/items", json=[change]).json()[0]["status"] == "saved"

    assert copy(app, ann, source, target, items=["BOOK"])["problems"] == []
    [copied] = items(ann, target)
    [child] = ann.get(f"{REFERENCES}/{target}/items/{copied['key']}/children").json()
    assert (child["fields"], child["tags"]) == ({"title": "Appendix", "filename": "a.txt"}, ["x"])
    assert ann.get(f"{REFERENCES}/{target}/items/{child['key']}/file").content == b"text"


def test_a_missing_file_does_not_stop_the_copy(app: RunningApp, ann: TestClient) -> None:
    ann.post(f"{REFERENCES}/local/items", json=[{"key": "BOOK", "type": "book", "fields": {"title": "A"}}])
    key = attach(ann, "local", "BOOK")
    [path] = app.core.settings.data_dir.rglob(f"{key}/a.txt")
    path.unlink()
    result = copy(app, ann, "local", "second", items=["BOOK"])
    assert result["problems"] == ["a.txt: the file was not copied. The storage does not have this file"]
    [copied] = items(ann, "second")
    [child] = ann.get(f"{REFERENCES}/second/items/{copied['key']}/children").json()
    assert child["fields"] == {"title": "a.txt"}


def test_what_does_not_fit(app: RunningApp, ann: TestClient) -> None:
    changes = [
        {"key": "BOOK", "type": "book", "fields": {"title": "A", "ISBN": "1"}},
        {"key": "LAW", "type": "statute", "fields": {"nameOfAct": "B"}},
    ]
    ann.post(f"{REFERENCES}/local/items", json=changes)
    result = copy(app, ann, "local", "remote", items=["BOOK", "LAW"])
    assert result["copied"] == 1
    assert result["problems"] == ["A: the library has no fields for ISBN", "B: the library has no type 'statute'"]


def test_repeating_the_job_changes_nothing(app: RunningApp, ann: TestClient) -> None:
    ann.post(f"{REFERENCES}/local/items", json=[{"key": "BOOK", "type": "book", "fields": {"title": "A"}}])
    copy(app, ann, "local", "second", items=["BOOK"])
    [copied] = items(ann, "second")
    [original] = items(ann, "local")
    manager = app.core.jobs.manager
    [finished] = manager.store.list()

    class Context:
        job_id = finished.id

        def report_threadsafe(self, **_: int) -> None:
            """Nobody is waiting."""

    # As if the server had stopped before the job was marked as done
    job_type = manager.types["clipboard.copy"]
    again = asyncio.run(job_type.handler(Context(), job_type.params_model.model_validate(finished.params)))
    assert again["copied"] == 1
    assert items(ann, "second") == [copied]
    assert items(ann, "local") == [original]


def test_rights(app: RunningApp, ann: TestClient) -> None:
    body = {"library": "other", "items": ["A"]}
    assert ann.post(f"{COPIES}/local/copies", json=body).status_code == 404
    assert ann.post(f"{COPIES}/local/copies", json={**body, "library": "local"}).status_code == 400


def test_relations(app: RunningApp, ann: TestClient) -> None:
    def to_item(target: str) -> Json:
        return {"predicate": "http://purl.org/spar/cito/cites", "kind": "item", "object": target}

    since = {"predicate": "http://schema.org/startDate", "kind": "text", "object": "1990"}
    statements = [to_item("B"), {**to_item("C"), "qualifiers": [since]}, to_item("second/D"), to_item("other/E")]
    changes = [
        {"key": key, "type": "book", "fields": {"title": key}, "statements": statements if key == "A" else []}
        for key in ("A", "B", "C")
    ]
    ann.post(f"{REFERENCES}/local/items", json=changes)
    assert copy(app, ann, "local", "second", items=["A", "B"])["problems"] == []
    [first, second] = items(ann, "second")
    assert [each["object"] for each in first["statements"]] == [
        second["key"],
        "local/C",
        "D",
        "other/E",
        "local/A",
    ]
    [original] = [item for item in items(ann, "local") if item["key"] == "A"]
    ids = [item["statements"][1]["id"] for item in (first, original)]
    assert all(ids) and ids[0] != ids[1], "It is another statement"


def same(item: Json) -> list[str]:
    return [each["object"] for each in item["statements"] if each["predicate"] == SAME_AS]


def test_every_pair_points_to_each_other(app: RunningApp, ann: TestClient) -> None:
    ann.post(f"{REFERENCES}/local/items", json=[{"key": "A", "type": "book", "fields": {"title": "A"}}])
    copy(app, ann, "local", "second", items=["A"])
    copy(app, ann, "local", "remote", items=["A"])
    [original], [second], [remote] = (items(ann, library) for library in ("local", "second", "remote"))
    assert same(original) == [f"second/{second['key']}", f"remote/{remote['key']}"]
    assert same(second) == same(remote) == ["local/A"]


def test_without_the_right_to_change_the_originals(app: RunningApp, ann: TestClient) -> None:
    ann.post(f"{REFERENCES}/local/items", json=[{"key": "A", "type": "book", "fields": {"title": "A"}}])
    project = app.core.access.find_project("books")
    app.core.access.set_library(project.id, "local", read_only=True)
    result = copy(app, ann, "local", "second", items=["A"])
    assert (result["copied"], result["problems"]) == (1, [])
    assert [same(item) for item in items(ann, "second")] == [["local/A"]]
    assert [same(item) for item in items(ann, "local")] == [[]]


def test_somebody_else_changes_the_original(app: RunningApp, ann: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    ann.post(f"{REFERENCES}/local/items", json=[{"key": "A", "type": "book", "fields": {"title": "A"}}])
    content = type(app.core.services.one(LibraryStore).open("local", None))
    save = content.save
    changed: list[bool] = []

    def save_later(self: Any, changes: Any) -> Any:
        # Before the first change of the original
        if not changed and changes[0].key == "A":
            changed.append(True)
            save(self, [changes[0].model_copy(update={"statements": None, "fields": {"title": "B"}})])
        return save(self, changes)

    monkeypatch.setattr(content, "save", save_later)
    assert copy(app, ann, "local", "second", items=["A"])["problems"] == []
    [original] = items(ann, "local")
    assert changed and original["fields"]["title"] == "B" and len(same(original)) == 1
