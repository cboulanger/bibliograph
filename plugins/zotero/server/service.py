"""Connections with Zotero, and the synchronization in the background."""

import hashlib
import shutil
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from bibliograph.plugin_api import LibraryEvent, LibraryUnavailable, NotFound, PluginContext, new_key
from pydantic import BaseModel
from zotero_replica import (
    AccessDenied,
    Cancelled,
    Fetch,
    Files,
    KeyAccess,
    Kind,
    Limit,
    Phase,
    Progress,
    Remote,
    Replica,
    ReplicaError,
    Storage,
    Synchronizer,
)

from .relations import RULES
from .settings import FileMode, LibraryConfig, Mode

ACCESS_LIFETIME = 600.0
"""Seconds after which Zotero is asked again what the key allows"""
AFTER_CHANGE = 2.0
"""Seconds between a change in Bibliograph and the synchronization, so that several changes go together"""
AFTER_SYNC = 5.0
"""Seconds in which opening a library does not synchronize it again"""
FIRST_RETRY = 30.0
LAST_RETRY = 3600.0
REPORT_INTERVAL = 1.0
PUBLISH_INTERVAL = 3.0
"""Seconds between two updates of the clients while a library is downloaded"""
WORKERS = 3
STOP_TIMEOUT = 20.0

_META_ADDRESS = "bibliograph_address"
_META_KEY = "bibliograph_key"
_META_STORAGE = "bibliograph_storage"
_META_ACCESS = "bibliograph_can_write"
_META_CONTENT = "bibliograph_content"
_CONTENT = "2"
"""What we read of the objects. Another number lets the store read all of them again. 2: with statements"""


class Status(BaseModel):
    """How a library is connected with Zotero."""

    mode: Mode
    can_edit: bool = False
    limit: Limit | None = None
    """Why nothing can be changed, if this is known"""
    phase: Phase | None = None
    """What the synchronization is doing. Null: nothing"""
    done: int = 0
    total: int = 0
    pending: int = 0
    """Changes that Zotero does not have yet"""
    pending_files: int = 0
    conflicts: int = 0
    problems: list[str] = []
    """Why Zotero has refused something, or a file could not be copied"""
    error: str = ""
    """Why the last synchronization has failed"""
    synchronized: float | None = None
    """Time of the last successful synchronization, in seconds since 1970"""


class StatusChanged(LibraryEvent, name="zotero.status"):
    """The state of the synchronization has changed."""

    status: Status


class Connection:
    """One library, as long as its settings stay the same."""

    def __init__(self, config: LibraryConfig, endpoint: str, directory: Path, token: str):
        """
        Args:
            config: The settings
            endpoint: Address of the web API
            directory: Where the local data of all libraries are
            token: Name for the data of this library
        """
        self.config = config
        self.endpoint = endpoint
        self._idle: list[Remote] = []
        self._lock = threading.Lock()
        self._access: tuple[float, KeyAccess] | None = None
        self.is_closed = False
        self.phase: Progress | None = None
        self.error = ""
        self.synchronized: float | None = None
        self.replica: Replica | None = None
        self.files: Files | None = None
        self.storage: Storage | None = None
        if config.mode is Mode.COPY:
            self._open_copy(directory, token)

    def _open_copy(self, directory: Path, token: str) -> None:
        self.replica = Replica(directory / "libraries" / f"{token}.db", RULES)
        if self.config.key_problem:
            # What is there can still be read. If the same key comes back, nothing has to be fetched again
            self.replica.set_meta(_META_ACCESS, "")
        else:
            self._note_settings(self.replica)
        if self.config.files is not FileMode.NONE:
            self.storage = self.config.open_storage(directory / "files" / token)
            self.files = Files(
                self.replica,
                self.storage,
                fetch=Fetch(self.config.files),
                shared=self.config.shares_files,
            )

    def _note_settings(self, replica: Replica) -> None:
        """Compare the settings with those that the copy was made with."""
        key = hashlib.sha256(self.config.api_key.encode()).hexdigest()
        with replica.writing() as writer:
            if writer.meta(_META_KEY, key) != key:
                # Another key can see other things, for example notes
                writer.set_meta("version", "0")
                writer.set_meta(_META_ACCESS, "")
            if writer.meta(_META_STORAGE, self.config.storage_place) != self.config.storage_place:
                writer.forget_files()
            if writer.meta(_META_CONTENT) != _CONTENT:
                writer.touch(Kind.ITEM)
            writer.set_meta(_META_CONTENT, _CONTENT)
            writer.set_meta(_META_KEY, key)
            writer.set_meta(_META_STORAGE, self.config.storage_place)
            writer.set_meta(_META_ADDRESS, self.config.address.path)

    @contextmanager
    def remote(self) -> Iterator[Remote]:
        """Access to Zotero for one thread. The connection is kept for the next one.

        Raises:
            AccessDenied: If the key is missing
        """
        if self.config.key_problem:
            raise AccessDenied(self.config.key_problem)
        with self._lock:
            remote = self._idle.pop() if self._idle else None
        remote = remote or Remote(self.config.address, self.config.api_key or None, endpoint=self.endpoint)
        try:
            yield remote
        finally:
            with self._lock:
                keep = not self.is_closed and len(self._idle) < WORKERS
                if keep:
                    self._idle.append(remote)
            if not keep:
                remote.close()

    def access(self) -> KeyAccess:
        """What the key allows. The answer is remembered for some time."""
        known = self._access
        if known and time.monotonic() - known[0] < ACCESS_LIFETIME:
            return known[1]
        with self.remote() as remote:
            access = remote.access()
        self._access = (time.monotonic(), access)
        if self.replica:
            self.replica.set_meta(_META_ACCESS, "1" if access.can_write else "")
        return access

    def recheck(self) -> bool:
        """Ask Zotero again if nothing could be written, and return whether this has changed.

        Whoever finds a library read-only corrects the key or the group in Zotero, and should not have to wait.
        """
        known = self._access
        if known is None or known[1].can_write or time.monotonic() - known[0] < AFTER_SYNC:
            return False
        self.forget_access()
        return self.access().limit != known[1].limit

    @property
    def limit(self) -> Limit | None:
        """Why nothing can be written, as far as it is known."""
        return self._access[1].limit if self._access else None

    def forget_access(self) -> None:
        """Ask Zotero the next time, because it has refused something."""
        self._access = None

    @property
    def can_edit(self) -> bool:
        """Whether the key may write. Without a connection to Zotero, the local copy knows the last answer."""
        if self.replica:
            return bool(self.replica.meta(_META_ACCESS))
        return self.access().can_write

    def close(self) -> None:
        """Stop the synchronization, and wait until it has stopped."""
        self.is_closed = True
        if self.replica and self.replica.syncing.acquire(timeout=STOP_TIMEOUT):
            self.replica.syncing.release()
        with self._lock:
            idle, self._idle = self._idle, []
        for remote in idle:
            remote.close()


class Service:
    """Keeps the connections of all libraries, and synchronizes them."""

    def __init__(
        self,
        context: PluginContext,
        read_config: Callable[[str], LibraryConfig],
        endpoint: Callable[[], str],
        publish: Callable[[str], None],
    ):
        """
        Args:
            context: The context of the plugin
            read_config: Reads the settings of a library
            endpoint: Returns the address of the web API
            publish: Shows the users of a library what the synchronization has fetched
        """
        self._context = context
        self._read_config = read_config
        self._endpoint = endpoint
        self._publish = publish
        self._connections: dict[str, Connection] = {}
        self._due: dict[str, float] = {}
        self._running: set[str] = set()
        self._failures: dict[str, int] = {}
        self._changed = threading.Condition(threading.RLock())
        self._is_stopped = False
        self._workers = ThreadPoolExecutor(WORKERS, thread_name_prefix="zotero")
        self._scheduler = threading.Thread(target=self._schedule, name="zotero-scheduler", daemon=True)

    def start(self) -> None:
        """Start to synchronize regularly."""
        self._clean_up()
        for library in self._context.libraries.list():
            if self._token(library.id, create=False):
                self._due[library.id] = time.monotonic() + AFTER_SYNC
        self._scheduler.start()

    def stop(self) -> None:
        """Stop everything. What is not synchronized yet stays stored."""
        with self._changed:
            self._is_stopped = True
            connections = list(self._connections.values())
            self._connections.clear()
            self._changed.notify_all()
        for connection in connections:
            connection.is_closed = True
        self._workers.shutdown(cancel_futures=True)
        for connection in connections:
            connection.close()
        if self._scheduler.is_alive():
            self._scheduler.join()

    # Connections

    def connection(self, library_id: str) -> Connection:
        """The connection of a library with its present settings.

        Raises:
            LibraryUnavailable: If the settings are not complete
        """
        with self._changed:
            connection = self._connections.get(library_id)
            endpoint = self._endpoint()
            if connection and connection.endpoint != endpoint:
                connection.is_closed = True  # What is running stops soon
                connection = None
            if connection is None:
                config = self._read_config(library_id)
                token = self._token(library_id, create=True)
                connection = Connection(config, endpoint, self._context.directory, token)
                self._connections[library_id] = connection
            return connection

    def known(self, library_id: str) -> Replica | None:
        """The local copy of a library, also if it is not used at the moment."""
        token = self._token(library_id, create=False)
        path = self._context.directory / "libraries" / f"{token}.db"
        return Replica(path, RULES) if token and path.exists() else None

    def reconnect(self, library_id: str) -> None:
        """Use other settings from now on."""
        with self._changed:
            connection = self._connections.pop(library_id, None)
            self._failures.pop(library_id, None)
        if connection:
            connection.close()
        if self.connection(library_id).replica:
            self.request(library_id)
        self.report(library_id)

    def forget(self, library_id: str) -> None:
        """Stop to use a library that was deleted, and delete its local data. Files in other places stay."""
        with self._changed:
            connection = self._connections.pop(library_id, None)
            self._due.pop(library_id, None)
            self._failures.pop(library_id, None)
        if connection:
            connection.close()
        self._clean_up()

    def _token(self, library_id: str, *, create: bool) -> str:
        """Name of the files of a library. Another library with the same ID, after this one was deleted, gets another."""
        store = self._context.library_settings
        token = store.get(library_id, "token")
        if isinstance(token, str):
            return token
        if not create:
            return ""
        new = f"{library_id}-{new_key()}"
        store.set(library_id, {"token": new})
        return new

    def _clean_up(self) -> None:
        """Delete the local data of libraries that do not exist any more."""
        used = {self._token(library.id, create=False) for library in self._context.libraries.list()}
        for path in (self._context.directory / "libraries").glob("*.db*"):
            if path.name.partition(".")[0] not in used:
                path.unlink(missing_ok=True)
        for path in (self._context.directory / "files").glob("*"):
            if path.name not in used:
                shutil.rmtree(path, ignore_errors=True)

    # Synchronization

    def request(self, library_id: str, delay: float = 0) -> None:
        """Synchronize a library soon."""
        with self._changed:
            due = time.monotonic() + delay
            self._due[library_id] = min(due, self._due.get(library_id, due))
            self._changed.notify_all()

    def changed(self, library_id: str) -> None:
        """Somebody has changed the local copy: send it soon, and tell the clients that it waits."""
        self.request(library_id, AFTER_CHANGE)
        self.report(library_id)

    def request_if_old(self, library_id: str) -> None:
        """Synchronize a library unless this has just happened."""
        connection = self.connection(library_id)
        last = connection.synchronized
        if last is None or time.time() - last > AFTER_SYNC:
            self.request(library_id)

    def status(self, library_id: str) -> Status:
        """How the library is doing."""
        connection = self.connection(library_id)
        config = connection.config
        if connection.replica is None:
            try:
                return Status(mode=config.mode, can_edit=connection.can_edit, limit=connection.limit)
            except ReplicaError as error:
                return Status(mode=config.mode, error=str(error))
        pending = connection.replica.pending()
        progress = connection.phase
        return Status(
            mode=config.mode,
            can_edit=connection.can_edit,
            limit=connection.limit,
            phase=progress.phase if progress else None,
            done=progress.done if progress else 0,
            total=progress.total if progress else 0,
            pending=pending.objects,
            pending_files=pending.files,
            conflicts=pending.conflicts,
            problems=list(pending.problems),
            error=connection.error,
            synchronized=connection.synchronized,
        )

    def report(self, library_id: str) -> None:
        """Tell the clients about the status."""
        self._context.emit(StatusChanged(library=library_id, status=self.status(library_id)))

    def _schedule(self) -> None:
        while True:
            with self._changed:
                if self._is_stopped:
                    return
                now = time.monotonic()
                waiting = {key: due for key, due in self._due.items() if key not in self._running}
                for library_id in [key for key, due in waiting.items() if due <= now]:
                    del self._due[library_id]
                    del waiting[library_id]
                    self._running.add(library_id)
                    self._workers.submit(self._work, library_id)
                self._changed.wait(max(0.0, min(waiting.values()) - now) if waiting else None)

    def _work(self, library_id: str) -> None:
        delay: float | None = None
        try:
            delay = self._synchronize(library_id)
        except (NotFound, LibraryUnavailable):
            pass  # The library was deleted, or has no settings any more
        except Exception:
            self._context.logger.exception("Library '%s' cannot be synchronized", library_id)
            delay = LAST_RETRY
        finally:
            with self._changed:
                self._running.discard(library_id)
                if delay is not None:
                    self.request(library_id, delay)
                self._changed.notify_all()

    def _synchronize(self, library_id: str) -> float | None:
        """Synchronize a library once, and return the seconds until the next time. None: when somebody asks for it."""
        connection = self.connection(library_id)
        replica = connection.replica
        if replica is None:
            return None
        reported = published = time.monotonic()

        def report(progress: Progress) -> None:
            nonlocal reported, published
            is_new = connection.phase is None or connection.phase.phase is not progress.phase
            connection.phase = progress
            now = time.monotonic()
            # Files can take a long time, and nobody should wait for them
            is_ready = is_new and progress.phase is Phase.FILES
            if is_ready or progress.phase is Phase.DOWNLOAD and progress.done and now - published > PUBLISH_INTERVAL:
                self._publish(library_id)
                published = time.monotonic()
            if is_new or now - reported > REPORT_INTERVAL:
                reported = now
                self.report(library_id)

        delay: float | None = connection.config.minutes * 60 or None
        try:
            connection.recheck()
            access = connection.access()
            if not access.can_read:
                raise AccessDenied("The key for Zotero does not allow reading this library")
            with connection.remote() as remote:
                Synchronizer(
                    replica,
                    remote,
                    connection.files,
                    can_write=access.can_write,
                    report=report,
                    is_cancelled=lambda: connection.is_closed,
                ).run()
        except Cancelled:
            return None  # Whoever has stopped it continues with other settings
        except ReplicaError as error:
            connection.error = str(error)
            connection.forget_access()
            failures = self._failures[library_id] = self._failures.get(library_id, 0) + 1
            delay = min(FIRST_RETRY * 2 ** (failures - 1), LAST_RETRY)
            self._context.logger.warning("Library '%s' was not synchronized: %s", library_id, error)
        else:
            connection.error = ""
            connection.synchronized = time.time()
            self._failures.pop(library_id, None)
        finally:
            connection.phase = None
        self._publish(library_id)
        self.report(library_id)
        return delay


def is_synchronized_elsewhere(replica: Replica, address: str) -> bool:
    """Whether a local copy belongs to another library in Zotero."""
    known = replica.meta(_META_ADDRESS)
    return bool(known) and known != address and replica.meta("version", "0") != "0"


def storage_of(replica: Replica) -> str:
    """Where the files of a local copy are."""
    return replica.meta(_META_STORAGE)
