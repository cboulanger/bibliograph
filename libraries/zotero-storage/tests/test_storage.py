"""All kinds of storage."""

import hashlib
import socket
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from zotero_storage import (
    FileInfo,
    LocalStorage,
    NotFound,
    S3Storage,
    Storage,
    Unavailable,
    WebDavStorage,
)
from zotero_storage.testing import s3_server, webdav_server


def md5_of(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


@pytest.fixture(scope="session")
def webdav(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[str, Path]]:
    """A WebDAV server with the user `ann`, and the directory with its files."""
    root = tmp_path_factory.mktemp("webdav")
    with webdav_server(root, "ann", "secret") as address:
        yield address, root


@pytest.fixture(scope="session")
def s3() -> Iterator[str]:
    """The address of an S3 service with the bucket `files`."""
    with s3_server("files") as address:
        yield address


@pytest.fixture(params=["local", "webdav", "s3"])
def storage(request: pytest.FixtureRequest, tmp_path: Path) -> Storage:
    if request.param == "local":
        return LocalStorage(tmp_path / "files")
    if request.param == "webdav":
        return WebDavStorage(request.getfixturevalue("webdav")[0], "ann", "secret", tmp_path.name)
    return S3Storage(
        "files", f"some/{tmp_path.name}", access_key="a", secret_key="b", endpoint=request.getfixturevalue("s3")
    )


def source(directory: Path, content: bytes) -> Path:
    path = directory / "source"
    path.write_bytes(content)
    return path


def info(path: Path, name: str) -> FileInfo:
    return FileInfo(name, md5_of(path), 1_700_000_000_000)


def test_storage(storage: Storage, tmp_path: Path) -> None:
    storage.check()
    target = tmp_path / "target"
    with pytest.raises(NotFound):
        storage.fetch("ABCD2345", "a.pdf", target)
    storage.delete("ABCD2345")
    assert storage.keys() == set()
    for name, content in (("Ünï #1 %20.pdf", b"first"), ("second.pdf", b"second" * 100_000)):
        path = source(tmp_path, content)
        storage.put("ABCD2345", path, info(path, name))
        storage.fetch("ABCD2345", name, target)
        assert target.read_bytes() == content
    assert storage.keys() == {"ABCD2345"}
    storage.delete("ABCD2345")
    with pytest.raises(NotFound):
        storage.fetch("ABCD2345", "second.pdf", target)
    with pytest.raises(ValueError):
        storage.fetch("../secret", "a.pdf", target)


def test_storage_that_does_not_work(webdav: tuple[str, Path], s3: str, tmp_path: Path) -> None:
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        nothing = f"http://127.0.0.1:{unused.getsockname()[1]}"
        (tmp_path / "file").write_text("")
        for storage in (
            WebDavStorage(webdav[0], "ann", "wrong-password"),
            WebDavStorage(nothing),
            S3Storage("missing", access_key="a", secret_key="b", endpoint=s3),
            LocalStorage(tmp_path / "file" / "below"),
        ):
            with pytest.raises((Unavailable, NotFound)) as error:
                storage.check()
            assert "wrong-password" not in str(error.value) and "127.0.0.1" not in str(error.value)


def test_webdav_has_the_format_of_the_app(webdav: tuple[str, Path], tmp_path: Path) -> None:
    storage = WebDavStorage(webdav[0], "ann", "secret")
    path = source(tmp_path, b"content")
    storage.put("ABCD2345", path, info(path, "a.pdf"))
    directory = webdav[1] / "zotero"
    with zipfile.ZipFile(directory / "ABCD2345.zip") as archive:
        assert archive.namelist() == ["a.pdf"]
    assert (directory / "ABCD2345.prop").read_text() == (
        f'<properties version="1"><mtime>1700000000000</mtime><hash>{md5_of(path)}</hash></properties>'
    )


def test_state_files_of_the_app(tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path / "files")
    path = source(tmp_path, b"old")
    storage.put("ABCD2345", path, info(path, "a.pdf"))
    directory = tmp_path / "files" / "ABCD2345"
    for name in (".zotero-reader-state", ".zotero-ft-cache", "left over"):
        (directory / name).write_text("text")
    storage.put("ABCD2345", path, info(path, "b.pdf"))
    assert {each.name for each in directory.iterdir()} == {"b.pdf", ".zotero-reader-state"}
