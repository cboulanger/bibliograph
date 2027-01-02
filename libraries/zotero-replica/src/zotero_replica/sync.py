"""Synchronizes a replica with Zotero, following https://www.zotero.org/support/dev/web_api/v3/syncing."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from itertools import batched

from .errors import Cancelled, LibraryChanged, Unavailable
from .files import Files
from .model import Data, Kind, patch
from .remote import BATCH_SIZE, Remote, authorship_of, data_of
from .replica import Replica, Stored

MAX_RESTARTS = 5


class Phase(StrEnum):
    """What the synchronization is doing."""

    DOWNLOAD = "download"
    UPLOAD = "upload"
    FILES = "files"


@dataclass(frozen=True)
class Progress:
    """How far the synchronization is."""

    phase: Phase
    done: int = 0
    total: int = 0


class Synchronizer:
    """Brings a replica and the library in Zotero to the same state.

    It can be stopped at any time: what was exchanged so far is stored, and the next run continues there.
    """

    def __init__(
        self,
        replica: Replica,
        remote: Remote,
        files: Files | None = None,
        *,
        can_write: bool = True,
        report: Callable[[Progress], None] = lambda progress: None,
        is_cancelled: Callable[[], bool] = lambda: False,
        sleep: Callable[[float], None] = time.sleep,
    ):
        """
        Args:
            replica: The local copy
            remote: The library in Zotero
            files: The files of attachments. None: they are left alone
            can_write: Whether the key may write. Otherwise local changes wait
            report: Receives the progress
            is_cancelled: Asked between two requests
            sleep: Waits before another attempt
        """
        self._replica = replica
        self._remote = remote
        self._files = files
        self._can_write = can_write
        self._report = report
        self._is_cancelled = is_cancelled
        self._sleep = sleep

    def run(self) -> None:
        """Download the changes of others, then upload the own ones, then exchange files.

        Raises:
            AccessDenied, NotFound: If the library cannot be read with this key
            Unavailable: If Zotero or the storage cannot be reached. What was exchanged before is stored
            Cancelled: If the caller has stopped it
        """
        with self._replica.syncing:
            self._exchange()
            if self._files:
                self._report(Progress(Phase.FILES))
                if self._can_write:
                    self._upload_files(self._files)
                self._files.clean_up()
                self._files.download(
                    self._remote,
                    self._stop,
                    lambda done, total: self._report(Progress(Phase.FILES, done, total)),
                )

    def _upload_files(self, files: Files) -> None:
        for _ in range(MAX_RESTARTS):
            if not files.upload(self._remote, self._stop):
                return
            # Zotero has changed the attachments. There can be new ones too, for files that both sides have changed
            self._exchange()

    def _exchange(self) -> None:
        for attempt in range(MAX_RESTARTS):
            try:
                self._download()
                if self._can_write:
                    self._upload()
                return
            except LibraryChanged:
                # Somebody is working in the library at the moment
                self._sleep(2**attempt)
        raise Unavailable("The library is changed all the time. Please try again later")

    def _stop(self) -> None:
        if self._is_cancelled():
            raise Cancelled("The synchronization was stopped")

    # Download

    def _download(self) -> None:
        self._stop()
        self._report(Progress(Phase.DOWNLOAD))
        since = self._version()
        listed: dict[Kind, dict[str, int]] = {}
        versions = set()
        for kind in Kind:
            listed[kind], version = self._remote.versions(kind, since)
            versions.add(version)
        settings, version = self._remote.settings(since)
        versions.add(version)
        with self._replica.writing() as writer:
            known = {kind: writer.versions(kind) for kind in Kind}
            unknown = writer.without_authorship()
        wanted = {
            kind: [key for key, version in listed[kind].items() if known[kind].get(key) != version] for kind in Kind
        }
        # From a time when the replica did not ask for the authors
        wanted[Kind.ITEM] = list(dict.fromkeys(wanted[Kind.ITEM] + unknown))
        total, done = sum(len(keys) for keys in wanted.values()), 0
        for kind, keys in wanted.items():
            for batch in batched(keys, BATCH_SIZE, strict=False):
                self._stop()
                self._report(Progress(Phase.DOWNLOAD, done, total))
                page = self._remote.query_objects(kind, batch)
                versions.add(page.version)
                with self._replica.writing() as writer:
                    for entry in page.objects:
                        authorship = authorship_of(entry) if kind is Kind.ITEM else None
                        writer.apply(kind, [data_of(entry)], authorship)
                done += len(batch)

        deleted: dict[Kind, list[str]]
        if since:
            gone, version = self._remote.deletions(since)
            versions.add(version)
            names = {Kind.COLLECTION: "collections", Kind.SEARCH: "searches", Kind.ITEM: "items"}
            deleted = {kind: gone.get(name, []) for kind, name in names.items()}
        else:
            # Everything was listed, so the rest does not exist. This also covers a first run that was interrupted
            gone = {}
            deleted = {kind: [key for key in known[kind] if key not in listed[kind]] for kind in Kind}
        with self._replica.writing() as writer:
            for kind, keys in deleted.items():
                writer.apply_deletions(kind, keys)
            writer.put_settings(settings)
            writer.delete_settings(gone.get("settings", []))
            if len(versions) == 1:
                writer.set_meta("version", str(versions.pop()))
                return
        # Something may have been missed between two requests
        raise LibraryChanged("The library has changed during the download")

    # Upload

    def _upload(self) -> None:
        for kind in (Kind.COLLECTION, Kind.ITEM):
            with self._replica.writing() as writer:
                waiting = writer.to_upload(kind)
            for number, batch in enumerate(batched(waiting, BATCH_SIZE, strict=False)):
                self._stop()
                self._report(Progress(Phase.UPLOAD, number * BATCH_SIZE, len(waiting)))
                self._send(kind, batch)
        for kind in (Kind.ITEM, Kind.COLLECTION):
            with self._replica.writing() as writer:
                gone = writer.to_delete(kind)
            for keys in batched(gone, BATCH_SIZE, strict=False):
                self._stop()
                version = self._remote.delete(kind, keys, self._version())
                with self._replica.writing() as writer:
                    writer.deletions_sent(kind, keys)
                    writer.set_meta("version", str(version))

    def _send(self, kind: Kind, batch: tuple[Stored, ...]) -> None:
        before = self._version()
        written = self._remote.write(kind, [self._outgoing(kind, stored) for stored in batch], before)
        changed_elsewhere = False
        with self._replica.writing() as writer:
            for place, stored in enumerate(batch):
                if place in written.saved:
                    data = written.saved[place]
                    version = data.get("version")
                    writer.uploaded(kind, stored.data, version if isinstance(version, int) else 0, data)
                elif place in written.unchanged:
                    writer.uploaded(kind, stored.data, stored.version, stored.data)
                elif place in written.failed:
                    code, message = written.failed[place]
                    changed_elsewhere |= code == 412
                    if code != 412:
                        writer.set_problem(kind, stored.key, message or f"Zotero has answered with the error {code}")
            # Zotero counts every object. If there are more, somebody else has written at the same time
            if written.version == before + len(written.saved) + len(written.unchanged):
                writer.set_meta("version", str(written.version))
            else:
                changed_elsewhere = True
        if changed_elsewhere:
            raise LibraryChanged("Somebody else has written to the library")

    def _outgoing(self, kind: Kind, stored: Stored) -> Data:
        data = patch(stored.data, stored.base)
        if self._files is None or not self._files.shared:
            # Zotero's storage sets these when it receives the file
            data = {name: value for name, value in data.items() if name not in ("md5", "mtime")}
        if kind is Kind.COLLECTION:
            data = {
                **data,
                "name": stored.data.get("name", ""),
                "parentCollection": stored.data.get("parentCollection") or False,
            }
        return {**data, "version": stored.version}

    def _version(self) -> int:
        return int(self._replica.meta("version", "0"))
