"""Files of attachments, in all kinds of storage."""

import hashlib
import io
import socket
import threading
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from zotero_replica import (
    Data,
    Fetch,
    FileInfo,
    Files,
    FileState,
    Kind,
    LibraryId,
    LocalStorage,
    NotFound,
    ObjectChanged,
    Remote,
    Replica,
    S3Storage,
    Side,
    Storage,
    Synchronizer,
    Unavailable,
    WebDavStorage,
    md5_of,
    safe_name,
)
from zotero_replica.testing import FakeZotero


@pytest.fixture(scope="session")
def webdav(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[str, Path]]:
    """A WebDAV server with the user `ann`, and the directory with its files."""
    from cheroot.wsgi import Server
    from wsgidav.wsgidav_app import WsgiDAVApp

    root = tmp_path_factory.mktemp("webdav")
    app = WsgiDAVApp(
        {
            "provider_mapping": {"/": str(root)},
            "simple_dc": {"user_mapping": {"*": {"ann": {"password": "secret"}}}},
            "verbose": 0,
            "logging": {"enable": False},
        }
    )
    server = Server(("127.0.0.1", 0), app, shutdown_timeout=1)
    server.prepare()
    threading.Thread(target=server.serve, daemon=True).start()
    yield f"http://127.0.0.1:{server.bind_addr[1]}", root
    server.stop()


@pytest.fixture(scope="session")
def s3() -> Iterator[str]:
    """The address of an S3 service with the bucket `files`."""
    import boto3
    from moto.server import ThreadedMotoServer

    server = ThreadedMotoServer("127.0.0.1", port=0, verbose=False)
    server.start()
    host, port = server.get_host_and_port()
    address = f"http://{host}:{port}"
    boto3.client(
        "s3", endpoint_url=address, region_name="us-east-1", aws_access_key_id="a", aws_secret_access_key="b"
    ).create_bucket(Bucket="files")
    yield address
    server.stop()


@pytest.fixture(params=["local", "webdav", "s3"])
def storage(request: pytest.FixtureRequest, tmp_path: Path) -> Storage:
    if request.param == "local":
        return LocalStorage(tmp_path / "files")
    if request.param == "webdav":
        return WebDavStorage(request.getfixturevalue("webdav")[0], "ann", "secret")
    return S3Storage("files", "some/prefix", access_key="a", secret_key="b", endpoint=request.getfixturevalue("s3"))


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
    for name, content in (("Ünï #1 %20.pdf", b"first"), ("second.pdf", b"second" * 100_000)):
        path = source(tmp_path, content)
        storage.put("ABCD2345", path, info(path, name))
        storage.fetch("ABCD2345", name, target)
        assert target.read_bytes() == content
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


@pytest.fixture
def zotero() -> Iterator[FakeZotero]:
    with FakeZotero() as server:
        yield server


class App:
    """A replica with files."""

    def __init__(self, zotero: FakeZotero, directory: Path, storage: Storage, fetch: Fetch, shared: bool = False):
        self.replica = Replica(directory / "replica.db")
        self.remote = Remote(LibraryId("user", 1), zotero.key, endpoint=zotero.endpoint)
        self.files = Files(self.replica, storage, fetch=fetch, shared=shared)

    def sync(self) -> None:
        Synchronizer(self.replica, self.remote, self.files).run()

    def read(self, key: str, connect: Callable[[], Remote] | None = None) -> tuple[bytes, str, str]:
        with self.files.open(key, connect or (lambda: self.remote)) as file:
            return file.path.read_bytes(), file.name, file.content_type


def offline() -> Remote:
    raise AssertionError("The file should be there already")


def test_both_directions(zotero: FakeZotero, storage: Storage, tmp_path: Path) -> None:
    library = zotero.library
    parent = library.put("items", {"itemType": "book", "title": "Book"})
    theirs = library.attach(b"theirs", "theirs.pdf", parent)
    app = App(zotero, tmp_path, storage, Fetch.ALWAYS)
    app.sync()
    assert app.read(theirs, offline) == (b"theirs", "theirs.pdf", "application/pdf")

    mine = app.files.add(source(tmp_path, b"mine"), "mine.pdf", "application/pdf", parent).key
    assert app.read(mine, offline)[0] == b"mine"
    assert app.replica.pending().files == 1
    app.sync()
    pending = app.replica.pending()
    assert (pending.objects, pending.files, pending.problems) == (0, 0, ())
    assert library.files[mine] == b"mine"
    assert library.objects["items"][mine]["md5"] == app.replica.get_many(Kind.ITEM, [mine])[mine].data["md5"]

    # Another version of the file, and an attachment that is gone
    library.files[theirs] = b"new"
    library.change(theirs, {"md5": md5_of(source(tmp_path, b"new")), "filename": "other.pdf"})
    library.delete("items", mine)
    app.sync()
    assert app.read(theirs, offline)[:2] == (b"new", "other.pdf")
    with pytest.raises(NotFound):
        app.read(mine)
    with pytest.raises(NotFound):
        storage.fetch(mine, "mine.pdf", tmp_path / "target")


def test_on_demand(zotero: FakeZotero, tmp_path: Path) -> None:
    key = zotero.library.attach(b"content", "a.pdf")
    app = App(zotero, tmp_path, LocalStorage(tmp_path / "files"), Fetch.ON_DEMAND)
    app.sync()
    assert app.replica.file(key) is None
    assert app.read(key)[0] == b"content"
    assert app.read(key, offline)[0] == b"content"


def test_missing_and_damaged_files(zotero: FakeZotero, tmp_path: Path) -> None:
    library = zotero.library
    missing, damaged, good = (
        library.attach(name.encode(), name) for name in ("missing.pdf", "damaged.pdf", "good.pdf")
    )
    del library.files[missing]
    app = App(zotero, tmp_path, LocalStorage(tmp_path / "files"), Fetch.ALWAYS)
    app.sync()
    assert app.read(good, offline)[0] == b"good.pdf"
    record = app.replica.file(missing)
    assert record and record.state is FileState.FAILED
    zotero.requests.clear()
    app.sync()
    assert not any(path.endswith("/file") for _, path in zotero.requests), "Not asked for again at once"

    library.files[damaged] = b"something else"
    library.change(damaged, {"md5": "0" * 32})
    with pytest.raises(Unavailable):
        app.sync()
    assert app.replica.file(damaged)


def test_web_pages(zotero: FakeZotero, tmp_path: Path) -> None:
    library = zotero.library
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as file:
        file.writestr("page.html", "<html>")
        file.writestr("image.png", "image")
    key = library.attach(b"<html>", "page.html", content_type="text/html")
    library.files[key] = archive.getvalue()
    library.archives.add(key)
    app = App(zotero, tmp_path, LocalStorage(tmp_path / "files"), Fetch.ALWAYS)
    app.sync()
    assert app.read(key, offline) == (archive.getvalue(), "page.html.zip", "application/zip")


def test_file_changed_on_both_sides(zotero: FakeZotero, tmp_path: Path) -> None:
    app = App(zotero, tmp_path, LocalStorage(tmp_path / "files"), Fetch.ALWAYS)
    key = app.files.add(source(tmp_path, b"mine"), "a.pdf", "application/pdf", None).key

    def interfere(method: str, path: str) -> None:
        if path.endswith("/file") and key not in zotero.library.files:
            zotero.library.files[key] = b"theirs"
            zotero.library.change(key, {"md5": "1" * 32})

    zotero.before = interfere
    app.sync()
    assert zotero.library.files[key] == b"theirs"
    assert app.read(key, offline)[0] == b"mine"
    [problem] = app.replica.pending().problems
    assert problem.startswith("a.pdf: ")


def test_changing_a_file(zotero: FakeZotero, storage: Storage, tmp_path: Path) -> None:
    library = zotero.library
    parent = library.put("items", {"itemType": "book", "title": "Book"})
    key = library.attach(b"one", "a.txt", parent, "text/plain")
    app = App(zotero, tmp_path, storage, Fetch.ON_DEMAND)
    app.sync()
    before = app.replica.get_many(Kind.ITEM, [key])[key]

    def write(old: bytes, new: bytes) -> None:
        seen = md5_of(source(tmp_path, old))
        app.files.replace(key, source(tmp_path, new), seen, lambda: app.remote)

    write(b"one", b"two")
    assert app.replica.get_many(Kind.ITEM, [key])[key].sequence > before.sequence
    write(b"two", b"three")
    with pytest.raises(ObjectChanged):
        write(b"two", b"late")
    assert app.read(key, offline) == (b"three", "a.txt", "text/plain")
    app.sync()
    assert library.files[key] == b"three"
    pending = app.replica.pending()
    assert (pending.objects, pending.files, pending.problems) == (0, 0, ())

    # Somebody changes it while it is sent
    write(b"three", b"four")

    def interfere(method: str, path: str) -> None:
        if path == "upload":
            zotero.before = lambda method, path: None
            write(b"four", b"five")

    zotero.before = interfere
    app.sync()
    app.sync()
    assert app.read(key, offline)[0] == library.files[key] == b"five"
    assert not app.replica.pending().problems


def test_changing_a_file_on_both_sides(zotero: FakeZotero, tmp_path: Path) -> None:
    library = zotero.library
    parent = library.put("items", {"itemType": "book", "title": "Book"})
    key = library.attach(b"one", "a.txt", parent, "text/plain")
    app = App(zotero, tmp_path, LocalStorage(tmp_path / "files"), Fetch.ALWAYS)
    app.sync()
    app.files.replace(key, source(tmp_path, b"mine"), hashlib.md5(b"one").hexdigest(), offline)
    library.files[key] = b"theirs"
    library.change(key, {"md5": hashlib.md5(b"theirs").hexdigest()})
    app.sync()
    assert not app.replica.conflicts()
    assert app.read(key, offline)[0] == library.files[key] == b"theirs"
    [other] = library.files.keys() - {key}
    assert library.files[other] == b"mine"
    copy = library.objects["items"][other]
    assert str(copy["filename"]).startswith("a (conflict ") and str(copy["filename"]).endswith(").txt")
    assert copy["parentItem"] == parent


def test_changing_a_file_that_is_deleted_in_zotero(zotero: FakeZotero, tmp_path: Path) -> None:
    key = zotero.library.attach(b"one", "a.txt", None, "text/plain")
    app = App(zotero, tmp_path, LocalStorage(tmp_path / "files"), Fetch.ALWAYS)
    app.sync()
    app.files.replace(key, source(tmp_path, b"mine"), hashlib.md5(b"one").hexdigest(), offline)
    zotero.library.delete("items", key)
    app.sync()
    [conflict] = app.replica.conflicts()
    app.replica.resolve(conflict.kind, conflict.key, Side.LOCAL)
    app.sync()
    assert zotero.library.files[key] == b"mine"


def test_storage_shared_with_the_app(zotero: FakeZotero, webdav: tuple[str, Path], tmp_path: Path) -> None:
    storage = WebDavStorage(webdav[0], "ann", "secret")
    app = App(zotero, tmp_path, storage, Fetch.ALWAYS, shared=True)
    key = app.files.add(source(tmp_path, b"mine"), "mine.pdf", "application/pdf", None).key
    app.sync()
    after: Data = zotero.library.objects["items"][key]
    assert after["md5"] == md5_of(tmp_path / "source") and after["mtime"]
    assert not zotero.library.files
    # The app writes the file, and changes the checksum in Zotero
    path = source(tmp_path, b"theirs")
    theirs = zotero.library.attach(b"theirs", "theirs.pdf")
    zotero.library.files.clear()
    storage.put(theirs, path, info(path, "theirs.pdf"))
    app.sync()
    assert app.read(theirs, offline)[0] == b"theirs"
    app.files.replace(theirs, source(tmp_path, b"changed"), hashlib.md5(b"theirs").hexdigest(), offline)
    app.sync()
    assert app.read(theirs, offline)[0] == b"changed"
    assert zotero.library.objects["items"][theirs]["md5"] == hashlib.md5(b"changed").hexdigest()


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("../../etc/passwd", "_.._etc_passwd"),
        ("a\x00b\n.pdf", "a_b_.pdf"),
        ("..", "ABCD2345"),
        ("ü" * 300 + ".pdf", "ü" * 98 + ".pdf"),
    ],
)
def test_names_of_files(name: str, expected: str) -> None:
    assert safe_name(name, "ABCD2345") == expected
