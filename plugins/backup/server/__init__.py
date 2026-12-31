"""Snapshots of libraries: made by hand, at regular intervals, and before older content is restored."""

import shutil
import sqlite3
import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterator

from bibliograph.plugin_api import (
    LOCAL,
    ArchivePart,
    File,
    InvalidRequest,
    Library,
    LibraryDeleted,
    LibraryRestored,
    LibrarySnapshots,
    Permission,
    PluginSettings,
    RestoreStep,
    SettingField,
    SnapshotsChanged,
    delete,
    get,
    migration,
    new_key,
    on,
    on_start,
    post,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import JsonValue

from .snapshots import Reason, Snapshot, Snapshots

MAX_MANUAL = 50
"""For each library"""
LAST_RUN = "last_run"
CHECK_INTERVAL = 60.0
"""Seconds"""

FIELDS = [
    SettingField(
        id="hours",
        labels={"en": "Hours between two snapshots", "de": "Stunden zwischen zwei Sicherungen"},
        kind="number",
        default=24,
        help={
            "en": "Libraries that have not changed are left out. 0 switches the regular snapshots off.",
            "de": "Bibliotheken, die sich nicht geändert haben, werden ausgelassen. 0 schaltet die regelmäßigen Sicherungen aus.",
        },
    ),
    SettingField(
        id="keep",
        labels={"en": "Number of regular snapshots to keep", "de": "Anzahl der aufbewahrten regelmäßigen Sicherungen"},
        kind="number",
        default=14,
        help={
            "en": "For each library. Those that somebody has made by hand stay until somebody deletes them.",
            "de": "Für jede Bibliothek. Von Hand erstellte bleiben, bis jemand sie löscht.",
        },
    ),
]


class Archive(LibrarySnapshots):
    """Shows the snapshots to other plugins."""

    def __init__(self, find: Callable[[str], Snapshots]):
        self._find = find

    def read_all(self, library: str) -> Iterator[sqlite3.Connection]:
        """All snapshots of a library."""
        return self._find(library).read_all()


class NothingToKeep(ArchivePart):
    """The mark of a library tells which snapshots belong to it. A library from an archive is another one."""

    def write(self, library: str) -> JsonValue:
        """Nothing."""
        return None

    def read(self, library: str, data: JsonValue) -> None:
        """Nothing was written, so there is nothing to read."""


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @migration(File.LIBRARY, 1)
    def mark_library(self, connection: sqlite3.Connection) -> None:
        """Another library can get the ID of a deleted one, but must not get its snapshots."""
        connection.execute("CREATE TABLE backup_mark (mark TEXT NOT NULL)")
        connection.execute("INSERT INTO backup_mark VALUES (?)", (new_key(),))

    @provides(PluginSettings)
    def plugin_settings(self) -> PluginSettings:
        """How often snapshots are made, and how many are kept."""
        self._settings = PluginSettings(self.context.plugin_id, self.context.settings, FIELDS, check=self.back_up_all)
        return self._settings

    @provides(LibrarySnapshots)
    def archive(self) -> LibrarySnapshots:
        """For plugins that keep something for the snapshots."""
        return Archive(lambda library: self._snapshots(self.context.libraries.get(library)))

    @provides(ArchivePart)
    def archive_part(self) -> ArchivePart:
        """Tells that archives lack nothing."""
        return NothingToKeep()

    @on_start
    def start(self) -> None:
        """Start the thread that makes snapshots."""
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._stopped = threading.Event()
        thread = threading.Thread(target=self._run, name="backup", daemon=True)
        self.context.on_stop(lambda: thread.join(timeout=10))
        self.context.on_stop(self._stopped.set)
        thread.start()

    @on(LibraryDeleted)
    def forget_library(self, event: LibraryDeleted) -> None:
        """Snapshots of deleted libraries stay for administrators, unless nobody wants the library back."""
        if not event.forever:
            return
        for directory in (self.context.directory / "libraries").glob("*-*"):
            # The mark after the last hyphen is unknown now, because the file is gone
            if directory.name.rpartition("-")[0] == event.library:
                shutil.rmtree(directory, ignore_errors=True)

    @get("/libraries/{library}/snapshots", Permission.MANAGE)
    def list_snapshots(self, library: str) -> list[Snapshot]:
        """The snapshots of a library, the newest first."""
        return self._snapshots(self._library(library)).list()

    @post("/libraries/{library}/snapshots", Permission.MANAGE)
    def create_snapshot(self, library: str) -> Snapshot:
        """Make a snapshot now."""
        snapshots = self._snapshots(self._library(library))
        with self._locks[library]:
            if sum(snapshot.reason is Reason.MANUAL for snapshot in snapshots.list()) >= MAX_MANUAL:
                raise InvalidRequest(f"There are already {MAX_MANUAL} snapshots. Please delete one first")
            created = snapshots.create(self.context.libraries.open(library), Reason.MANUAL)
        assert created
        return created

    @post("/libraries/{library}/snapshots/{snapshot}/restore", Permission.MANAGE, status_code=204)
    def restore_snapshot(self, library: str, snapshot: str) -> None:
        """Replace the content of a library. A snapshot of the present content is made before."""
        snapshots = self._snapshots(self._library(library))
        steps = self.context.services(RestoreStep)
        database = self.context.libraries.open(library)

        def adjust(current: sqlite3.Connection, restored: sqlite3.Connection) -> None:
            for step in steps:
                step.adjust(current, restored)

        with self._locks[library]:
            file = snapshots.file(snapshot)
            snapshots.create(database, Reason.BEFORE_RESTORE)
            self.context.libraries.replace(library, file, adjust)
            snapshots.thin_out(Reason.BEFORE_RESTORE, max(1, self._settings.number("keep")))
        self.context.logger.info("Library '%s' was restored from %s", library, snapshot)
        self.context.emit(LibraryRestored(library=library))

    @delete("/libraries/{library}/snapshots/{snapshot}", Permission.MANAGE, status_code=204)
    def delete_snapshot(self, library: str, snapshot: str) -> None:
        """Delete a snapshot."""
        self._snapshots(self._library(library)).delete(snapshot)
        self.context.emit(SnapshotsChanged(library=library))

    def _library(self, library_id: str) -> Library:
        library = self.context.libraries.get(library_id)
        if library.kind != LOCAL:
            raise InvalidRequest("The content of this library belongs to another system, which has its own backups")
        return library

    def _snapshots(self, library: Library) -> Snapshots:
        with self.context.libraries.open(library.id).read() as connection:
            mark = connection.execute("SELECT mark FROM backup_mark").fetchone()[0]
        return Snapshots(self.context.directory / "libraries" / f"{library.id}-{mark}")

    def _run(self) -> None:
        while not self._stopped.is_set():
            try:
                self._run_if_due()
            except Exception:
                self.context.logger.exception("Regular snapshots have failed")
            self._stopped.wait(CHECK_INTERVAL)

    def _run_if_due(self) -> None:
        last = self.context.settings.get(LAST_RUN)
        now = time.time()
        if not isinstance(last, int | float):
            # Not at once, because an installation begins without content
            self.context.settings.set(LAST_RUN, now)
            return
        hours = self._settings.number("hours")
        if hours <= 0 or now - last < hours * 3600:
            return
        self.context.settings.set(LAST_RUN, now)
        self.back_up_all()

    def back_up_all(self) -> str:
        """Make snapshots of all libraries that have changed, and of the file with users and rights.

        Returns:
            What was done, for administrators
        """
        keep = max(1, self._settings.number("keep"))
        made, failed = 0, []
        for library in self.context.libraries.list():
            if self._stopped.is_set():
                break
            if library.kind != LOCAL:
                continue
            try:
                with self._locks[library.id]:
                    snapshots = self._snapshots(library)
                    database = self.context.libraries.open(library.id)
                    made += snapshots.create(database, Reason.AUTOMATIC, only_changed=True) is not None
                    snapshots.thin_out(Reason.AUTOMATIC, keep)
                self.context.emit(SnapshotsChanged(library=library.id))
            except Exception:
                # The others need their snapshots all the same
                self.context.logger.exception("There is no snapshot of the library '%s'", library.id)
                failed.append(library.name)
        app = Snapshots(self.context.directory / "app")
        app.create(self.context.database, Reason.AUTOMATIC)
        app.thin_out(Reason.AUTOMATIC, keep)
        problems = f" These have failed: {', '.join(failed)}" if failed else ""
        return f"New snapshots of libraries: {made}.{problems}"
