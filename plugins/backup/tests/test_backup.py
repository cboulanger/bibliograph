import time
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.settings_store import SettingsStore
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

PLUGIN = "/api/v1/plugins/backup/libraries"
REFERENCES = "/api/v1/plugins/references/libraries"
FOLDERS = "/api/v1/plugins/folders/libraries"
DIRECTORIES: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    app = start_app("simulated_remote", plugin_dirs=DIRECTORIES)
    project = app.core.access.add_project("books")
    for library in ("local", "remote"):
        app.core.libraries.add(library, library, library)
        app.core.access.set_library(project.id, library)
    for name, right in (("ann", Right.MANAGE), ("ed", Right.EDIT)):
        user = app.core.access.add_user(name, "correct horse")
        app.core.access.set_member(project.id, user.id, right)
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    return app.login("ann")


def save(client: TestClient, title: str, **more: Any) -> Json:
    [result] = client.post(
        f"{REFERENCES}/local/items", json=[{"type": "book", "fields": {"title": title}, **more}]
    ).json()
    assert result["status"] == "saved", result
    item: Json = result["current"]
    return item


def titles(client: TestClient, **query: str) -> list[str]:
    rows = client.get(f"{REFERENCES}/local/items", params={"sort": "title", **query}).json()["items"]
    return [row["title"] for row in rows]


def snapshots(client: TestClient, library: str = "local") -> list[Json]:
    found: list[Json] = client.get(f"{PLUGIN}/{library}/snapshots").json()
    return found


def restore(client: TestClient, snapshot: Json) -> None:
    response = client.post(f"{PLUGIN}/local/snapshots/{snapshot['id']}/restore")
    assert response.status_code == 204, response.text


def test_restore_a_library(ann: TestClient) -> None:
    changed, deleted = save(ann, "Changed later"), save(ann, "Deleted later")
    created = ann.post(f"{PLUGIN}/local/snapshots").json()
    assert created["reason"] == "manual" and created["size"] > 0
    newer = save(ann, "Changed", key=changed["key"], version=changed["version"])
    added = save(ann, "Added later")
    ann.post(f"{REFERENCES}/local/deleted-items", json={deleted["key"]: deleted["version"]})
    assert titles(ann) == ["Added later", "Changed"]

    restore(ann, created)
    assert titles(ann) == ["Changed later", "Deleted later"]
    assert titles(ann, search="deleted") == ["Deleted later"]
    # Versions go on, so nobody can overwrite the restored content with what they have seen before
    now = ann.get(f"{REFERENCES}/local/items/{changed['key']}").json()
    assert now["version"] > added["version"] > newer["version"]
    stale = {"key": changed["key"], "version": newer["version"], "type": "book", "fields": {"title": "Stale"}}
    assert ann.post(f"{REFERENCES}/local/items", json=[stale]).json()[0]["status"] == "conflict"

    # The way back
    before = snapshots(ann)[0]
    assert before["reason"] == "before-restore"
    restore(ann, before)
    assert titles(ann) == ["Added later", "Changed"]


def test_changes_after_a_restore(app: RunningApp, ann: TestClient) -> None:
    # What clients and other systems use to find out what is new
    first = save(ann, "First")
    created = ann.post(f"{PLUGIN}/local/snapshots").json()
    second = save(ann, "Second")
    restore(ann, created)
    with app.core.libraries.open("local").read() as connection:
        rows = connection.execute("SELECT kind, key, version FROM references_deleted").fetchall()
        version = connection.execute("SELECT version FROM references_state").fetchone()[0]
    assert [tuple(row) for row in rows] == [("item", second["key"], version)]
    assert version > second["version"] > first["version"]


def test_who_may_restore_what(app: RunningApp, ann: TestClient) -> None:
    created = ann.post(f"{PLUGIN}/local/snapshots").json()
    editor = app.login("ed")
    assert editor.get(f"{PLUGIN}/local/snapshots").status_code == 403
    assert editor.post(f"{PLUGIN}/local/snapshots").status_code == 403
    assert editor.post(f"{PLUGIN}/local/snapshots/{created['id']}/restore").status_code == 403
    assert editor.delete(f"{PLUGIN}/local/snapshots/{created['id']}").status_code == 403
    # Content of other systems cannot go back
    assert ann.post(f"{PLUGIN}/remote/snapshots").status_code == 400
    assert ann.post(f"{PLUGIN}/local/snapshots/..%2F..%2Fapp/restore").status_code == 404
    assert ann.post(f"{PLUGIN}/local/snapshots/missing/restore").status_code == 404
    assert ann.delete(f"{PLUGIN}/local/snapshots/{created['id']}").status_code == 204
    assert snapshots(ann) == []


def test_a_damaged_snapshot_changes_nothing(app: RunningApp, ann: TestClient) -> None:
    save(ann, "Stays")
    created = ann.post(f"{PLUGIN}/local/snapshots").json()
    [file] = (app.core.settings.data_dir / "plugins" / "backup").rglob(f"{created['id']}.db")
    file.write_bytes(b"damaged" * 1000)
    assert ann.post(f"{PLUGIN}/local/snapshots/{created['id']}/restore").status_code == 400
    assert titles(ann) == ["Stays"]


def test_a_new_library_does_not_get_snapshots_of_a_deleted_one(app: RunningApp, ann: TestClient) -> None:
    ann.post(f"{PLUGIN}/local/snapshots")
    app.core.libraries.delete("local")
    app.core.libraries.add("local", "local")
    app.core.access.set_library(app.core.access.find_project("books").id, "local")
    assert snapshots(ann) == []


def test_regular_snapshots(app: RunningApp, ann: TestClient) -> None:
    admin = app.login("admin")
    address = "/api/v1/plugins/access_admin/plugin-settings/backup"
    assert admin.put(address, json={"hours": 24, "keep": 2}).status_code == 204

    def back_up() -> None:
        response = admin.post(f"{address}/check")
        assert response.status_code == 200, response.text

    save(ann, "First")
    back_up()
    back_up()  # Nothing has changed
    assert len(snapshots(ann)) == 1
    ann.post(f"{PLUGIN}/local/snapshots")
    for title in ("Second", "Third", "Fourth"):
        save(ann, title)
        back_up()
    assert [each["reason"] for each in snapshots(ann)] == ["automatic", "automatic", "manual"]
    restore(ann, snapshots(ann)[1])
    assert titles(ann) == ["First", "Second", "Third"]
    assert len(list((app.core.settings.data_dir / "plugins/backup/app").glob("*.db"))) == 2


def test_regular_snapshots_begin_when_they_are_due(app: RunningApp, ann: TestClient) -> None:
    save(ann, "First")
    admin = app.login("admin")
    settings = SettingsStore(app.core.database, "backup")

    def restart() -> None:
        for enabled in (False, True):
            assert admin.put("/api/v1/plugins/backup", json={"enabled": enabled}).status_code == 204

    restart()
    time.sleep(0.5)
    assert snapshots(ann) == []
    settings.set("last_run", time.time() - 25 * 3600)
    restart()
    for _ in range(100):
        if snapshots(ann):
            break
        time.sleep(0.05)
    assert [each["reason"] for each in snapshots(ann)] == ["automatic"]
    last = settings.get("last_run")
    assert isinstance(last, float) and time.time() - last < 60


def test_files_stay_as_long_as_a_snapshot_knows_them(app: RunningApp, ann: TestClient) -> None:
    book = save(ann, "Title", key="BOOK")
    files = f"{REFERENCES}/local/items/BOOK/files"
    known, unknown = (ann.post(files, params={"name": name}, content=b"text").json()["key"] for name in ("a", "b"))
    stored = app.core.settings.data_dir / "plugins" / "references" / "files"

    def keys() -> set[str]:
        app.settle()
        return {path.name for path in stored.glob("*/*")}

    def version(key: str) -> int:
        number: int = ann.get(f"{REFERENCES}/local/items/{key}").json()["version"]
        return number

    ann.post(f"{REFERENCES}/local/deleted-items", json={unknown: version(unknown)})
    created, other = (ann.post(f"{PLUGIN}/local/snapshots").json() for _ in range(2))
    assert ann.post(f"{REFERENCES}/local/deleted-items", json={"BOOK": version("BOOK")}).status_code == 200
    assert book["key"] == "BOOK" and keys() == {known, unknown}

    ann.delete(f"{PLUGIN}/local/snapshots/{other['id']}")
    assert keys() == {known}, "Only one of them is in a snapshot"
    restore(ann, created)
    assert ann.get(f"{REFERENCES}/local/items/{known}/file").content == b"text"

    ann.post(f"{REFERENCES}/local/deleted-items", json={"BOOK": version("BOOK")})
    for snapshot in snapshots(ann):
        ann.delete(f"{PLUGIN}/local/snapshots/{snapshot['id']}")
    assert keys() == set()


@pytest.mark.parametrize("forever", [False, True])
def test_snapshots_of_a_deleted_library(app: RunningApp, ann: TestClient, forever: bool) -> None:
    for library in ("local", "local-2"):
        if library != "local":
            app.core.libraries.add(library, library)
            app.core.access.set_library(app.core.access.find_project("books").id, library)
        assert ann.post(f"{PLUGIN}/{library}/snapshots").status_code == 200
    app.core.libraries.delete("local", forever=forever)
    app.settle()
    directories = list((app.core.settings.data_dir / "plugins" / "backup" / "libraries").iterdir())
    assert len(directories) == (1 if forever else 2)
    assert snapshots(ann, "local-2")
