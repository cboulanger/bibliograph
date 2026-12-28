"""Where the files of attachments are kept: in a local directory, on a WebDAV server or in S3.

WebDAV and S3 are reached through fsspec, whose implementations are installed with the extras `webdav` and `s3`.
"""

import shutil
import uuid
import zipfile
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING
from xml.etree import ElementTree

from .errors import NotFound, StorageError, Unavailable
from .keys import is_key

if TYPE_CHECKING:
    from fsspec import AbstractFileSystem

MAX_NAME = 200
"""Bytes. Most file systems allow 255"""
TIMEOUT = 60.0
APP_FILES = ".zotero-"
"""Beginning of the names of files with which the Zotero app notes the state of an attachment, in its local directory"""
TEXT_CACHE = ".zotero-ft-cache"
"""The text of the document. It is wrong once the document has changed"""


@dataclass(frozen=True)
class FileInfo:
    """What Zotero knows about a file."""

    name: str
    md5: str
    mtime: int
    """Milliseconds"""


class Storage(ABC):
    """Keeps one file for each attachment. The methods raise `Unavailable` if the storage cannot be reached."""

    @abstractmethod
    def put(self, key: str, source: Path, info: FileInfo) -> None:
        """Store a file, in the place of an older one."""

    @abstractmethod
    def fetch(self, key: str, name: str, target: Path) -> None:
        """Copy a file to a local path.

        Raises:
            NotFound: If the storage does not have it
        """

    @abstractmethod
    def delete(self, key: str) -> None:
        """Delete the file of an attachment. Nothing happens if there is none."""

    @abstractmethod
    def keys(self) -> set[str]:
        """The keys of all attachments with a file."""

    @abstractmethod
    def check(self) -> None:
        """Write and delete something, to see whether the settings are right."""


def safe_name(name: str, key: str) -> str:
    """A file name that cannot lead to another directory. Names come from other people."""
    clean = "".join("_" if each in '/\\:*?"<>|' or not each.isprintable() else each for each in name).strip(" .")
    if not clean:
        return key
    stem, dot, extension = clean.rpartition(".")
    if len(clean.encode()) > MAX_NAME:
        extension = extension[:20] if dot else ""
        room = MAX_NAME - len(extension.encode()) - 1
        clean = (stem or clean).encode()[:room].decode(errors="ignore") + (f".{extension}" if extension else "")
    return clean


def _check_key(key: str) -> str:
    if not is_key(key):
        raise ValueError("This is not the key of an attachment")
    return key


class LocalStorage(Storage):
    """A local directory with one directory for each attachment, as in the data directory of Zotero.

    The files of the Zotero app about the state of an attachment stay when its file changes, except for the text.
    """

    def __init__(self, directory: Path):
        """
        Args:
            directory: It is created if it does not exist
        """
        self._directory = directory

    def put(self, key: str, source: Path, info: FileInfo) -> None:
        directory = self._directory / _check_key(key)
        with _local_errors():
            directory.mkdir(parents=True, exist_ok=True)
            # Readers see either the old or the new file
            temporary = directory / f".{uuid.uuid4().hex}"
            try:
                shutil.copyfile(source, temporary)
                temporary.replace(directory / safe_name(info.name, key))
            finally:
                temporary.unlink(missing_ok=True)
            for other in directory.iterdir():
                is_state = other.name.startswith(APP_FILES) and other.name != TEXT_CACHE
                if other.name != safe_name(info.name, key) and other.is_file() and not is_state:
                    other.unlink()

    def fetch(self, key: str, name: str, target: Path) -> None:
        source = self._directory / _check_key(key) / safe_name(name, key)
        if not source.is_file():
            raise NotFound("The storage does not have this file")
        with _local_errors():
            shutil.copyfile(source, target)

    def delete(self, key: str) -> None:
        directory = self._directory / _check_key(key)
        if directory.is_dir():
            with _local_errors():
                shutil.rmtree(directory)

    def keys(self) -> set[str]:
        if not self._directory.is_dir():
            return set()
        with _local_errors():
            return {each.name for each in self._directory.iterdir() if is_key(each.name) and each.is_dir()}

    def check(self) -> None:
        with _local_errors():
            self._directory.mkdir(parents=True, exist_ok=True)
            probe = self._directory / f".{uuid.uuid4().hex}"
            probe.write_bytes(b"")
            probe.unlink()


@contextmanager
def _local_errors() -> Iterator[None]:
    try:
        yield
    except OSError as error:
        raise Unavailable(f"The directory for files cannot be used: {error.strerror or 'unknown error'}") from error


class _RemoteStorage(Storage):
    """What the storages in a file system of fsspec have in common."""

    def __init__(self, files: "AbstractFileSystem", root: str, label: str):
        """
        Args:
            files: The file system
            root: Directory in it, without a slash at the end
            label: Name for messages
        """
        self._files = files
        self._root = root
        self._label = label

    def _path(self, name: str) -> str:
        return f"{self._root}/{name}" if self._root else name

    def check(self) -> None:
        probe = self._path(f"check-{uuid.uuid4().hex}")
        with self._errors():
            self._make_root()
            self._files.pipe_file(probe, b"test")
            self._files.rm_file(probe)

    def _list(self, directory: str) -> list[str]:
        """The paths in a directory. There are none if it does not exist."""
        try:
            return list(self._files.ls(directory, detail=False, refresh=True))
        except FileNotFoundError:
            return []

    def _make_root(self) -> None:
        if self._root:
            self._files.makedirs(self._root, exist_ok=True)

    @contextmanager
    def _errors(self) -> Iterator[None]:
        try:
            yield
        except FileNotFoundError as error:
            raise NotFound("The storage does not have this file") from error
        except StorageError:
            raise
        except Exception as error:
            # Each implementation has errors of its own, and their messages can contain addresses
            raise Unavailable(f"{self._label} cannot be used. Please check the address and the credentials") from error


class S3Storage(_RemoteStorage):
    """A bucket of Amazon S3, or of a service with the same interface. The names are `<prefix>/<key>/<file name>`."""

    def __init__(
        self,
        bucket: str,
        prefix: str = "",
        *,
        access_key: str = "",
        secret_key: str = "",
        endpoint: str = "",
        region: str = "",
    ):
        """
        Args:
            bucket: Name of the bucket. It has to exist
            prefix: Beginning of all names
            access_key: Empty: the credentials of the environment, for example of the server on which this runs
            secret_key: Belongs to `access_key`
            endpoint: Address of a service other than Amazon
            region: Region of the bucket
        """
        from s3fs import S3FileSystem

        files = S3FileSystem(
            key=access_key or None,
            secret=secret_key or None,
            endpoint_url=endpoint or None,
            client_kwargs={"region_name": region} if region else {},
            use_listings_cache=False,
            skip_instance_cache=True,
        )
        super().__init__(files, "/".join(part for part in (bucket, prefix.strip("/")) if part), "The S3 storage")

    def _make_root(self) -> None:
        """There are no directories in S3, and the bucket is not ours to create."""

    def put(self, key: str, source: Path, info: FileInfo) -> None:
        name = f"{_check_key(key)}/{safe_name(info.name, key)}"
        with self._errors():
            self._files.put_file(str(source), self._path(name))
            for other in self._names(key):
                if not other.endswith(f"/{name}"):
                    self._files.rm_file(other)

    def fetch(self, key: str, name: str, target: Path) -> None:
        path = self._path(f"{_check_key(key)}/{safe_name(name, key)}")
        with self._errors():
            self._files.get_file(path, str(target))

    def delete(self, key: str) -> None:
        with self._errors():
            for name in self._names(_check_key(key)):
                self._files.rm_file(name)

    def keys(self) -> set[str]:
        with self._errors():
            return {name for path in self._list(self._root) if is_key(name := path.rstrip("/").rpartition("/")[2])}

    def _names(self, key: str) -> list[str]:
        return self._list(self._path(key))


class WebDavStorage(_RemoteStorage):
    """A directory on a WebDAV server, in the format of the Zotero app.

    There are two files for each attachment: `<key>.zip` with the file, and `<key>.prop` with its checksum and time. If the
    app uses the same address, both share the files.
    """

    def __init__(self, address: str, username: str = "", password: str = "", directory: str = "zotero"):
        """
        Args:
            address: The same as in the settings of the Zotero app, without `zotero` at the end
            username: Empty: no login
            password: Belongs to `username`
            directory: Below the address. The app always uses `zotero`
        """
        from webdav4.fsspec import WebdavFileSystem

        files = WebdavFileSystem(
            address.rstrip("/"),
            auth=(username, password) if username else None,
            timeout=TIMEOUT,
            skip_instance_cache=True,
        )
        super().__init__(files, directory, "The WebDAV server")

    def put(self, key: str, source: Path, info: FileInfo) -> None:
        archive = source.with_name(f"{uuid.uuid4().hex}.zip")
        try:
            if zipfile.is_zipfile(source) and not info.name.endswith(".zip") and _contains(source, info.name):
                shutil.copyfile(source, archive)  # A web page with what belongs to it is an archive already
            else:
                with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as file:
                    file.write(source, info.name)
            properties = ElementTree.Element("properties", version="1")
            ElementTree.SubElement(properties, "mtime").text = str(info.mtime)
            ElementTree.SubElement(properties, "hash").text = info.md5
            with self._errors():
                self._make_root()
                # The app takes a file without `.prop` for missing, so this one comes last
                self._remove(f"{_check_key(key)}.prop")
                self._files.put_file(str(archive), self._path(f"{key}.zip"), overwrite=True)
                self._files.pipe_file(self._path(f"{key}.prop"), ElementTree.tostring(properties))
        finally:
            archive.unlink(missing_ok=True)

    def fetch(self, key: str, name: str, target: Path) -> None:
        path = self._path(f"{_check_key(key)}.zip")
        archive = target.with_name(f"{uuid.uuid4().hex}.zip")
        try:
            with self._errors():
                self._files.get_file(path, str(archive))
            with zipfile.ZipFile(archive) as file:
                names = [each for each in file.namelist() if not each.endswith("/")]
                if len(names) != 1:
                    shutil.copyfile(archive, target)
                    return
                with file.open(names[0]) as source, target.open("wb") as copy:
                    shutil.copyfileobj(source, copy)
        except zipfile.BadZipFile as error:
            raise Unavailable("The file on the WebDAV server is damaged") from error
        finally:
            archive.unlink(missing_ok=True)

    def delete(self, key: str) -> None:
        with self._errors():
            for ending in ("prop", "zip"):
                self._remove(f"{_check_key(key)}.{ending}")

    def keys(self) -> set[str]:
        with self._errors():
            names = [path.rpartition("/")[2] for path in self._list(self._root)]
        return {key for name in names if name.endswith(".zip") and is_key(key := name.removesuffix(".zip"))}

    def _remove(self, name: str) -> None:
        try:
            self._files.rm_file(self._path(name))
        except FileNotFoundError:
            pass


def _contains(archive: Path, name: str) -> bool:
    with zipfile.ZipFile(archive) as file:
        return name in file.namelist()
