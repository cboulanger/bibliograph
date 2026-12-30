"""Tests of the plugin: a library that was exported and imported is the same, and nothing is left of a failed import."""

import json
import time
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.library_api import (
    Creator,
    Entity,
    EntityKind,
    FolderChange,
    Item,
    ItemChange,
    ItemQuery,
    LibraryContent,
    LibraryStore,
    ObjectKind,
    Qualifier,
    Statement,
    Status,
)
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient
from fastapi_jobqueue import JobCancelled, JobContext
from zotero_replica.testing import FakeZotero

from conftest import StartApp

ARCHIVES = "/api/v1/plugins/library_archive"
SEARCHES = "/api/v1/plugins/search/libraries"
ORCID = "https://orcid.org/0000-0002-1825-0097"
DIRECTORIES = (ROOT / "plugins", ROOT / "tests" / "plugins")

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    app = start_app("library_archive", "search", "backup", "sample", "simulated_remote", plugin_dirs=DIRECTORIES)
    app.core.access.add_project("Target")
    return app


@pytest.fixture
def mia(app: RunningApp) -> TestClient:
    """A manager of the library `old`."""
    return app.add_user("mia", "old", Right.MANAGE)


@pytest.fixture
def admin(app: RunningApp) -> TestClient:
    return app.login("admin")


def content_of(app: RunningApp, library: str) -> LibraryContent:
    return app.core.services.one(LibraryStore).open(library, None)


def wait(app: RunningApp, started: Json) -> Json:
    """The result of a job, or its error as `error`."""
    for _ in range(1500):
        job = app.core.jobs.manager.store.get(started["job"])
        assert job
        if job.finished:
            return job.result if isinstance(job.result, dict) else {"error": str(job.error)}
        time.sleep(0.02)
    raise TimeoutError


def export(app: RunningApp, client: TestClient, library: str, target: Path) -> Json:
    response = client.post(f"{ARCHIVES}/libraries/{library}/exports")
    assert response.status_code == 200, response.text
    result = wait(app, response.json())
    assert "error" not in result, result
    download = client.get(f"{ARCHIVES}/libraries/{library}/exports/{result['file']}")
    assert download.status_code == 200, download.text
    assert f"{library}.bibliograph.zip" in download.headers["Content-Disposition"]
    target.write_bytes(download.content)
    return result


def upload(client: TestClient, path: Path, part_size: int = 5000) -> str:
    upload_id: str = client.post(f"{ARCHIVES}/uploads").json()["id"]
    content = path.read_bytes()
    for offset in range(0, len(content), part_size):
        part = content[offset : offset + part_size]
        response = client.put(f"{ARCHIVES}/uploads/{upload_id}", params={"offset": offset}, content=part)
        assert response.status_code == 204, response.text
    return upload_id


def load(app: RunningApp, client: TestClient, path: Path, library: str, **more: Any) -> Json:
    new = {"id": library, "name": library.capitalize(), **more}
    response = client.post(f"{ARCHIVES}/uploads/{upload(client, path)}/import", json=new)
    assert response.status_code == 200, response.text
    return wait(app, response.json())


def everything(app: RunningApp, library: str) -> tuple[dict[str, Json], dict[str, Json], list[Entity]]:
    """Items and folders by their keys, without versions, and names."""
    content = content_of(app, library)
    items = {item.key: item.model_dump(exclude={"version"}) for item in content.get(content.changes(0).items)}
    folders = {folder.key: folder.model_dump(exclude={"version"}) for folder in content.folders()}
    return items, folders, content.entities()


def save(content: LibraryContent, *changes: ItemChange) -> list[Item]:
    results = content.save(changes)
    assert [result.status for result in results] == [Status.SAVED] * len(changes), results
    return [result.current for result in results if result.current]


def fill(app: RunningApp, library: str, tmp_path: Path) -> None:
    """Put an item of every type and everything else that a library can have into it."""
    content = content_of(app, library)
    schema = content.schema
    [above] = content.save_folders([FolderChange(key="ABOVE", name="Above & more")])
    [below] = content.save_folders([FolderChange(key="BELOW", name="Below", parent="ABOVE")])
    assert above.status is below.status is Status.SAVED
    changes = []
    for number, (name, info) in enumerate(schema.types.items()):
        if name in ("note", "attachment"):
            continue
        roles = [
            Creator(role=role, family="Smith", given="Ann" if number % 2 else None, pids=[ORCID] if number % 3 else [])
            for role in info.creators
        ]
        with_pids = {field: ["https://example.org/x"] for field in info.fields if schema.fields[field].names}
        changes.append(
            ItemChange(
                key=f"ITEM{number}",
                type=name,
                fields={field: f"{field} <i>ü</i>\nof {name}" for field in info.fields},
                pids=with_pids,
                creators=roles,
                tags=["Law", name],
                folders=["ABOVE", "BELOW"] if number % 2 else ["BELOW"],
            )
        )
    items = save(content, *changes)
    qualified = Statement(
        predicate="http://purl.org/spar/cito/cites",
        kind=ObjectKind.ITEM,
        object=items[1].key,
        qualifiers=[Qualifier(predicate="http://example.org/page", kind=ObjectKind.TEXT, object="12", language="en")],
    )
    elsewhere = Statement(predicate="http://purl.org/dc/terms/relation", kind=ObjectKind.ITEM, object="other/KEY")
    save(
        content,
        ItemChange(key=items[0].key, version=items[0].version, statements=[qualified, elsewhere]),
        ItemChange(key="NOTE1", type="note", parent=items[0].key, fields={"note": "<p>One</p>"}, tags=["A tag"]),
        ItemChange(key="NOTE2", type="note", parent=items[0].key, fields={"note": "<p>Two</p>"}, trashed=True),
        ItemChange(key="NOTE3", type="note", fields={"note": "<p>Alone</p>"}, folders=["BELOW"]),
        ItemChange(key="LINK", type="attachment", parent=items[2].key, fields={"url": "https://example.org"}),
        ItemChange(key=items[2].key, version=items[2].version, trashed=True),
    )
    source = tmp_path / "source"
    source.write_bytes(bytes(range(256)) * 100)
    content.add_file(source, "Ein Übungs-Text 100%#1.pdf", "application/pdf", items[0].key, "FILE2222")
    content.save_entity(Entity(pid=ORCID, kind=EntityKind.PERSON, name="Carberry, Josiah", note="A note"))


def test_round_trip(app: RunningApp, mia: TestClient, admin: TestClient, tmp_path: Path) -> None:
    fill(app, "old", tmp_path)
    for name in ("Law", "Ärger"):
        assert mia.post(f"{SEARCHES}/old/searches", json={"name": name, "text": f"tag:{name}"}).status_code == 200
    before = everything(app, "old")
    exported = export(app, mia, "old", tmp_path / "old.zip")
    assert (exported["files"], exported["missing_files"], exported["missing_plugins"]) == (1, [], [])

    # The dates would be the same by chance if this happened in the same second
    time.sleep(1.1)
    target = app.core.access.find_project("Target").id
    imported = load(app, admin, tmp_path / "old.zip", "new", project=target)
    assert imported == {"library": "new", "items": exported["items"], "adapted": 0, "missing_plugins": []}
    assert everything(app, "new") == before
    assert len(before[0]) == exported["items"] + 5
    new = content_of(app, "new")
    with new.open_file("FILE2222") as file:
        assert file.path.read_bytes() == bytes(range(256)) * 100
        assert (file.name, file.media_type) == ("Ein Übungs-Text 100%#1.pdf", "application/pdf")
    app.core.access.set_member(target, app.core.access.find_user("mia").id, Right.VIEW)
    searches = mia.get(f"{SEARCHES}/new/searches")
    assert [(each["name"], each["text"]) for each in searches.json()] == [("Ärger", "tag:Ärger"), ("Law", "tag:Law")]

    # The search index works, and the archive was deleted
    assert new.find_keys(ItemQuery(search="tag:Law"))
    assert not list((app.core.settings.data_dir / "plugins/library_archive/uploads").glob("*.zip"))


def test_data_of_other_plugins_are_named(app: RunningApp, mia: TestClient, tmp_path: Path) -> None:
    assert mia.post("/api/v1/plugins/sample/libraries/old/notes", json={"text": "Text"}).status_code == 201
    assert export(app, mia, "old", tmp_path / "old.zip")["missing_plugins"] == ["Sample"]


def test_missing_files_are_named(app: RunningApp, mia: TestClient, admin: TestClient, tmp_path: Path) -> None:
    fill(app, "old", tmp_path)
    for path in (app.core.settings.data_dir / "plugins/references/files").rglob("*.pdf"):
        path.unlink()
    result = export(app, mia, "old", tmp_path / "old.zip")
    assert (result["files"], result["missing_files"]) == (0, ["Ein Übungs-Text 100%#1.pdf"])
    assert "error" not in load(app, admin, tmp_path / "old.zip", "new")
    [attachment] = content_of(app, "new").get(["FILE2222"])
    assert "filename" not in attachment.fields


def test_library_of_another_system(app: RunningApp, admin: TestClient, tmp_path: Path) -> None:
    app.core.libraries.add("remote", "Remote", kind="remote")
    app.core.access.set_library(app.core.access.find_project("Target").id, "remote")
    manager = app.add_user("eve")
    eve = app.core.access.find_user("eve")
    app.core.access.set_member(app.core.access.find_project("Target").id, eve.id, Right.MANAGE)
    remote = content_of(app, "remote")
    save(
        remote,
        ItemChange(key="BOOK", type="book", fields={"title": "Here", "remoteField": "Special"}),
        ItemChange(key="NOTE", type="note", parent="BOOK", fields={"note": "<p>Text</p>"}),
    )
    source = tmp_path / "source"
    source.write_text("content")
    key = remote.add_file(source, "text.txt", "text/plain", "BOOK")
    export(app, manager, "remote", tmp_path / "remote.zip")
    result = load(app, admin, tmp_path / "remote.zip", "new")
    assert (result["items"], result["adapted"]) == (1, 1)
    new = content_of(app, "new")
    [book] = new.get(["BOOK"])
    assert book.fields == {"title": "Here", "extra": "remoteField: Special"}
    with new.open_file(key) as file:
        assert file.path.read_text() == "content"
    assert app.core.libraries.get("new").kind == "local"


@pytest.fixture
def zotero() -> Iterator[FakeZotero]:
    with FakeZotero("groups/7", key="key") as server:
        yield server


def wait_until(check: Callable[[], object]) -> None:
    end = time.monotonic() + 15
    while not check():
        assert time.monotonic() < end, "It takes too long"
        time.sleep(0.02)


def test_library_in_zotero(start_app: StartApp, zotero: FakeZotero, tmp_path: Path) -> None:
    app = start_app("library_archive", "zotero")
    admin = app.login("admin")
    administration = "/api/v1/plugins/access_admin"
    admin.put(f"{administration}/plugin-settings/zotero", json={"endpoint": zotero.endpoint})
    app.core.libraries.add("zotero", "In Zotero", kind="zotero")
    app.core.access.set_library(app.core.access.add_project("zotero").id, "zotero")
    manager = app.add_user("eve", "zotero", Right.MANAGE)
    settings = {"address": "https://www.zotero.org/groups/7/name", "api_key": "key"}

    def configure(mode: str) -> None:
        response = admin.put(f"{administration}/library-settings/zotero/zotero", json={**settings, "mode": mode})
        assert response.status_code == 204, response.text

    configure("direct")
    content = content_of(app, "zotero")
    [book] = save(content, ItemChange(type="book", fields={"title": "In Zotero"}, tags=["Law"]))
    save(content, ItemChange(type="note", parent=book.key, fields={"note": "<p>Text</p>"}))
    refused = manager.post(f"{ARCHIVES}/libraries/zotero/exports")
    assert refused.status_code == 400 and "set up a copy" in refused.text

    configure("copy")
    wait_until(lambda: len(content_of(app, "zotero").children([book.key])) == 1)
    export(app, manager, "zotero", tmp_path / "zotero.zip")
    assert "error" not in load(app, admin, tmp_path / "zotero.zip", "new")
    new = content_of(app, "new")
    [copied] = new.get([book.key])
    assert copied.fields["title"] == "In Zotero" and copied.tags == ["Law"]
    [note] = new.children([book.key])
    assert note.fields["note"] == "<p>Text</p>"


def damaged(path: Path, name: str, content: bytes | None) -> Path:
    """The archive with another file in it. None: the file is missing."""
    target = path.with_name("damaged.zip")
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(target, "w") as copy:
        for each in source.namelist():
            if each != name:
                copy.writestr(each, source.read(each))
        if content is not None:
            copy.writestr(name, content)
    return target


def test_nothing_is_left_of_a_failed_import(
    app: RunningApp, mia: TestClient, admin: TestClient, tmp_path: Path
) -> None:
    fill(app, "old", tmp_path)
    assert mia.post(f"{SEARCHES}/old/searches", json={"name": "Law", "text": "tag:Law"}).status_code == 200
    archive = tmp_path / "old.zip"
    export(app, mia, "old", archive)
    with zipfile.ZipFile(archive) as opened:
        [file] = [name for name in opened.namelist() if name.startswith("files/")]
        lines = opened.read("items.jsonl").splitlines(keepends=True)
    wrong_type = b"".join(lines[:-1]) + json.dumps({**json.loads(lines[-1]), "itemType": "novel"}).encode()
    files = app.core.settings.data_dir / "plugins/references/files"
    present = {path for path in files.rglob("*") if path.is_file()}
    for name, content, message in (
        (file, b"other", "was changed"),
        (file, None, "is missing"),
        ("items.jsonl", wrong_type, "no type 'novel'"),
        ("items.jsonl", b'{"key": "../x", "itemType": "book", "dateAdded": "", "dateModified": ""}\n', "wrong item"),
        ("parts/search.json", b'[{"name": 1}]', "saved searches"),
        ("names.jsonl", b'{"pid": "x", "kind": "person", "name": "x"}\n', "wrong name"),
    ):
        result = load(app, admin, damaged(archive, name, content), "new")
        assert message in result["error"], result
        app.settle()
        assert [library.id for library in app.core.libraries.list()] == ["old"]
        assert {path for path in files.rglob("*") if path.is_file()} == present
    assert "error" not in load(app, admin, archive, "new")


def test_an_import_that_was_interrupted(start_app: StartApp) -> None:
    app = start_app("library_archive")
    app.core.libraries.add("half", "Half")
    app.core.libraries.add("whole", "Whole")
    with app.core.database.write() as connection:
        connection.execute("INSERT INTO settings (key, value) VALUES ('library_archive.unfinished', '[\"half\"]')")
    again = start_app("library_archive")
    assert [library.id for library in again.core.libraries.list()] == ["whole"]


def test_cancelling_an_import(
    app: RunningApp, mia: TestClient, admin: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fill(app, "old", tmp_path)
    export(app, mia, "old", tmp_path / "old.zip")

    def report(context: JobContext, *, done: int, total: int) -> None:
        if done:
            raise JobCancelled

    monkeypatch.setattr(JobContext, "report_threadsafe", report)
    assert "error" in load(app, admin, tmp_path / "old.zip", "new")
    assert [library.id for library in app.core.libraries.list()] == ["old"]


def test_uploads(app: RunningApp, mia: TestClient, admin: TestClient, tmp_path: Path) -> None:
    export(app, mia, "old", tmp_path / "old.zip")
    found = admin.get(f"{ARCHIVES}/uploads/{upload(admin, tmp_path / 'old.zip')}").json()
    assert (found["library_id"], found["library_name"], found["items"]) == ("old-2", "old (2)", 0)
    assert [project["name"] for project in found["projects"]] == ["old", "Target"]

    upload_id = upload(admin, tmp_path / "old.zip")
    address = f"{ARCHIVES}/uploads/{upload_id}"
    assert admin.put(address, params={"offset": 1}, content=b"x").status_code == 409
    assert admin.post(f"{address}/import", json={"id": "old", "name": "New"}).status_code == 409
    assert admin.post(f"{address}/import", json={"id": "new", "name": "old"}).status_code == 409
    assert admin.post(f"{address}/import", json={"id": "../new", "name": "New"}).status_code == 422
    assert admin.post(f"{address}/import", json={"id": "n", "name": "N", "project": "x"}).status_code == 400
    assert admin.delete(address).status_code == 204
    assert admin.get(address).status_code == 404
    assert admin.get(f"{ARCHIVES}/uploads/..%2F..%2Fapp").status_code == 404

    (tmp_path / "text.zip").write_text("no archive")
    refused = admin.get(f"{ARCHIVES}/uploads/{upload(admin, tmp_path / 'text.zip')}")
    assert refused.status_code == 400 and "not a ZIP file" in refused.text


def test_rights(app: RunningApp, mia: TestClient, tmp_path: Path) -> None:
    ann = app.add_user("ann", "old", Right.EDIT)
    result = export(app, mia, "old", tmp_path / "old.zip")
    assert ann.post(f"{ARCHIVES}/libraries/old/exports").status_code == 403
    assert ann.get(f"{ARCHIVES}/libraries/old/exports/{result['file']}").status_code == 403
    for client in (ann, mia):
        assert client.post(f"{ARCHIVES}/uploads").status_code == 403

    # Another library with the same ID
    app.core.libraries.delete("old")
    app.settle()
    app.core.libraries.add("old", "Another")
    app.core.access.set_library(app.core.access.find_project("old").id, "old")
    assert mia.get(f"{ARCHIVES}/libraries/old/exports/{result['file']}").status_code == 404
