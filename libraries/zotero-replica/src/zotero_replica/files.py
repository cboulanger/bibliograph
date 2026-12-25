"""Exchanges the files of attachments between Zotero's storage and an own one."""

import tempfile
import time
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path

from .errors import AccessDenied, LibraryChanged, NotFound, Refused, ReplicaError, Unavailable
from .model import Data, Kind, has_file, new_key, now, text_of
from .remote import Remote, md5_in_archive, md5_of
from .replica import FileRecord, FileState, Replica, Stored
from .storage import FileInfo, Storage, safe_name

RETRY_AFTER = 24 * 3600
"""Seconds after which a file that Zotero does not have is asked for again"""


class Fetch(StrEnum):
    """When files are downloaded."""

    ALWAYS = "always"
    """All of them, with each synchronization"""
    ON_DEMAND = "on_demand"
    """When somebody opens them"""


@dataclass(frozen=True)
class OpenedFile:
    """A file to read. It exists only as long as the context of `Files.open`."""

    path: Path
    name: str
    content_type: str


class Files:
    """The files of one replica."""

    def __init__(self, replica: Replica, storage: Storage, *, fetch: Fetch = Fetch.ALWAYS, shared: bool = False):
        """
        Args:
            replica: The copy of the library
            storage: Where the files are kept
            fetch: When files are downloaded
            shared: The Zotero apps use the same storage, a `WebDavStorage`, instead of Zotero's own. Then nothing is
                exchanged with Zotero except the checksums. Zotero allows this only for the libraries of users
        """
        self._replica = replica
        self._storage = storage
        self._fetch = fetch
        self.shared = shared

    # For the application

    @contextmanager
    def open(self, key: str, connect: Callable[[], Remote]) -> Iterator[OpenedFile]:
        """Read the file of an attachment. It is downloaded if the storage does not have it.

        Args:
            key: Key of the attachment
            connect: Returns the access to Zotero, if it is needed

        Raises:
            NotFound: If there is no such file
        """
        item = self._attachment(key)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "file"
            record = self._replica.file(key)
            if self.shared:
                self._storage.fetch(key, text_of(item.data, "filename"), target)
            elif record and record.state is not FileState.FAILED and not self._is_outdated(record, item.data):
                self._storage.fetch(key, record.name, target)
            else:
                record = self._download(connect(), item.data, target)
            name = text_of(item.data, "filename") or key
            content_type = text_of(item.data, "contentType") or "application/octet-stream"
            if content_type != "application/zip" and _is_web_archive(target, name):
                name, content_type = f"{name}.zip", "application/zip"
            yield OpenedFile(target, safe_name(name, key), content_type)

    def add(self, source: Path, name: str, content_type: str, parent: str | None) -> Stored:
        """Create an attachment with a file.

        Args:
            source: The file. It is copied
            name: Its name
            content_type: Media type, for example `application/pdf`
            parent: Key of the item that it belongs to
        """
        key = new_key()
        name = safe_name(name, key)
        info = FileInfo(name, md5_of(source), int(time.time() * 1000))
        self._storage.put(key, source, info)
        data: Data = {
            "key": key,
            "itemType": "attachment",
            "linkMode": "imported_file",
            "title": name,
            "accessDate": "",
            "url": "",
            "note": "",
            "contentType": content_type,
            "charset": "",
            "filename": name,
            "tags": [],
            "relations": {},
            "dateAdded": now(),
        }
        if parent:
            data["parentItem"] = parent
        if self.shared:
            data |= {"md5": info.md5, "mtime": info.mtime}
        state = FileState.STORED if self.shared else FileState.TO_UPLOAD
        with self._replica.writing() as writer:
            stored = writer.put(Kind.ITEM, data, 0)
            writer.put_file(FileRecord(key, name, info.md5, info.mtime, state))
        return stored

    # For the synchronization

    def upload(self, remote: Remote, stop: Callable[[], None]) -> int:
        """Send new files to Zotero's storage, and return their number. The attachments have to be there already."""
        waiting = [record for record in self._replica.files().values() if record.state is FileState.TO_UPLOAD]
        items = self._replica.get_many(Kind.ITEM, [record.key for record in waiting])
        sent = 0
        for record in waiting:
            stop()
            item = items.get(record.key)
            if self.shared or item is None or not item.version:
                continue
            try:
                with tempfile.TemporaryDirectory() as directory:
                    source = Path(directory) / "file"
                    self._storage.fetch(record.key, record.name, source)
                    remote.upload(record.key, source, record.name, record.mtime, record.base_md5)
            except (AccessDenied, LibraryChanged, NotFound, Refused) as error:
                self._note(replace(record, problem=f"{record.name}: {error}"))
            else:
                self._note(replace(record, state=FileState.STORED, base_md5="", problem=""))
                sent += 1
        return sent

    def download(self, remote: Remote, stop: Callable[[], None], progress: Callable[[int, int], None]) -> None:
        """Fetch the files that the storage does not have."""
        if self.shared or self._fetch is not Fetch.ALWAYS:
            return
        records = self._replica.files()
        wanted = [
            item.data
            for item in self._replica.all(Kind.ITEM)
            if has_file(item.data) and self._is_missing(records.get(item.key), item.data)
        ]
        for number, data in enumerate(wanted):
            stop()
            progress(number, len(wanted))
            with tempfile.TemporaryDirectory() as directory:
                try:
                    self._download(remote, data, Path(directory) / "file")
                except (AccessDenied, NotFound, Refused):
                    pass  # It is noted. The others can still be fetched

    def clean_up(self) -> None:
        """Delete the files of attachments that do not exist any more."""
        records = self._replica.files()
        for key in records.keys() - self._replica.get_many(Kind.ITEM, records).keys():
            self._storage.delete(key)
            with self._replica.writing() as writer:
                writer.delete_file(key)

    # Helpers

    def _attachment(self, key: str) -> Stored:
        item = self._replica.get(Kind.ITEM, key)
        if item is None or not has_file(item.data):
            raise NotFound("There is no such file")
        return item

    @staticmethod
    def _is_outdated(record: FileRecord, data: Data) -> bool:
        """Whether Zotero has another file. One that is not uploaded yet is never replaced."""
        md5 = text_of(data, "md5")
        return record.state is not FileState.TO_UPLOAD and bool(md5) and md5 != record.md5

    def _is_missing(self, record: FileRecord | None, data: Data) -> bool:
        if not text_of(data, "md5"):
            return False  # Zotero does not have it either
        if record is None or self._is_outdated(record, data):
            return True
        return record.state is FileState.FAILED and time.time() - record.tried > RETRY_AFTER

    def _download(self, remote: Remote, data: Data, target: Path) -> FileRecord:
        key, name, md5 = str(data["key"]), text_of(data, "filename"), text_of(data, "md5")
        name = safe_name(name, key)
        mtime = data.get("mtime")
        record = FileRecord(key, name, md5, mtime if isinstance(mtime, int) else 0, FileState.STORED)
        try:
            download = remote.download(key, target)
            found = md5_in_archive(target, text_of(data, "filename")) if download.is_archive else md5_of(target)
            if md5 and found not in (md5, None):
                raise Unavailable("The file from Zotero is damaged")
            if not md5:
                record = replace(record, md5=found or "")
            self._storage.put(key, target, FileInfo(name, record.md5, record.mtime))
        except ReplicaError as error:
            if not isinstance(error, Unavailable):
                failed = replace(record, state=FileState.FAILED, problem=f"{name}: {error}", tried=time.time())
                self._note(failed)
            raise
        self._note(record)
        return record

    def _note(self, record: FileRecord) -> None:
        with self._replica.writing() as writer:
            writer.put_file(record)


def _is_web_archive(path: Path, name: str) -> bool:
    """Whether this is a web page that Zotero has packed together with its images."""
    if name.lower().endswith((".zip", ".docx", ".xlsx", ".pptx", ".epub", ".odt", ".ods", ".odp", ".jar")):
        return False
    return zipfile.is_zipfile(path)
