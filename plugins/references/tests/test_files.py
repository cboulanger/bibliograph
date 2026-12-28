"""Files of attachments in Bibliograph's own libraries. `test_references.py` tests what all kinds of libraries have."""

from collections.abc import Iterator
from pathlib import Path
from zipfile import ZipFile

import pytest
from bibliograph.access import Right
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient
from zotero_storage.testing import webdav_server

from conftest import StartApp

BASE = "/api/v1/plugins/references/libraries/books"
SETTINGS = "/api/v1/plugins/access_admin/library-settings/books/references"


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    app = start_app()
    app.core.libraries.add("books", "Books")
    app.core.access.set_library(app.core.access.add_project("books").id, "books")
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    client = app.add_user("ann", "books", Right.EDIT)
    client.post(f"{BASE}/items", json=[{"key": "BOOK", "type": "book", "fields": {"title": "A"}}])
    return client


@pytest.fixture
def admin(app: RunningApp) -> TestClient:
    app.core.access.add_user("root", "correct horse", is_admin=True)
    return app.login("root")


@pytest.fixture
def webdav(tmp_path: Path) -> Iterator[tuple[str, Path]]:
    directory = tmp_path / "webdav"
    directory.mkdir()
    with webdav_server(directory, "ann", "secret") as address:
        yield address, directory


def attach(client: TestClient, name: str, content: bytes) -> str:
    response = client.post(f"{BASE}/items/BOOK/files", params={"name": name}, content=content)
    assert response.status_code == 200, response.text
    key: str = response.json()["key"]
    return key


def stored(app: RunningApp) -> dict[str, Path]:
    """The files in the data directory by the keys of the attachments."""
    directory = app.core.settings.data_dir / "plugins" / "references" / "files"
    return {path.parent.name: path for path in directory.glob("*/*/*")}


def test_files_are_stored_as_in_zotero(app: RunningApp, ann: TestClient) -> None:
    key = attach(ann, "../Ünï.pdf", b"content")
    assert [(path.name, path.read_bytes()) for path in stored(app).values()] == [("_Ünï.pdf", b"content")]
    opened = ann.get(f"{BASE}/items/{key}/file")
    assert opened.content == b"content"
    response = ann.post(f"{BASE}/items/GONE/files", params={"name": "a.txt"}, content=b"x")
    assert response.status_code == 404
    response = ann.post(f"{BASE}/items/{key}/files", params={"name": "a.txt"}, content=b"x")
    assert response.status_code == 404, "Attachments have no attachments"
    assert set(stored(app)) == {key}


def test_only_editors_add_files(app: RunningApp, ann: TestClient) -> None:
    key = attach(ann, "a.txt", b"content")
    eve = app.add_user("eve", "books", Right.VIEW)
    assert eve.get(f"{BASE}/items/{key}/file").content == b"content"
    assert eve.post(f"{BASE}/items/BOOK/files", params={"name": "b.txt"}, content=b"x").status_code == 403


def test_files_on_a_webdav_server(
    app: RunningApp, ann: TestClient, admin: TestClient, webdav: tuple[str, Path]
) -> None:
    address, directory = webdav
    response = admin.put(SETTINGS, json={"storage": "webdav", "webdav_url": "nowhere"})
    assert response.status_code == 400
    settings = {"storage": "webdav", "webdav_url": address, "webdav_user": "ann", "webdav_password": "secret"}
    assert admin.put(SETTINGS, json=settings).status_code == 204
    assert admin.post(f"{SETTINGS}/check").json()["message"] == "The storage for files works."

    key = attach(ann, "a.txt", b"content")
    [archive] = directory.glob(f"bibliograph-books-*/{key}.zip")
    with ZipFile(archive) as file:
        assert file.namelist() == ["a.txt"]
    assert archive.with_suffix(".prop").exists()
    assert ann.get(f"{BASE}/items/{key}/file").content == b"content"
    assert not stored(app)

    # The files would not be found any more
    response = admin.put(SETTINGS, json={"storage": "local"})
    assert response.status_code == 400 and "1 of them" in response.text


def test_another_directory(app: RunningApp, ann: TestClient, admin: TestClient, tmp_path: Path) -> None:
    key = attach(ann, "a.txt", b"content")
    target = tmp_path / "elsewhere"
    assert admin.put(SETTINGS, json={"path": str(target)}).status_code == 400
    [path] = stored(app).values()
    directory = path.parents[1]
    target.mkdir()
    directory.rename(target / directory.name)
    assert admin.put(SETTINGS, json={"path": str(target)}).status_code == 204
    assert ann.get(f"{BASE}/items/{key}/file").content == b"content"


def test_deleting_the_library(app: RunningApp, ann: TestClient) -> None:
    attach(ann, "a.txt", b"content")
    app.core.libraries.delete("books")
    app.settle()
    assert not stored(app)
