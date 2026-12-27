"""Fetches records in the background, one after the other."""

import logging
import threading
import time
from collections.abc import Callable

from bibliograph.plugin_api import AuthorityRecord, NotFound, ServiceUnavailable
from pydantic import ValidationError

from .records import Records

ANNOUNCE_EVERY = 5.0
ANNOUNCE_AT = 200
IDLE = 600.0
PAUSE = 60.0
"""After a service did not answer"""


class Fetcher:
    """A thread that runs from `start` to `stop`."""

    def __init__(
        self,
        records: Records,
        prefixes: Callable[[], list[str]],
        fetch: Callable[[str], AuthorityRecord],
        announce: Callable[[tuple[str, ...]], None],
        logger: logging.Logger,
    ):
        """
        Args:
            records: Knows what is wanted, and keeps what was fetched
            prefixes: How the identifiers begin that can be fetched at the moment
            fetch: Asks the authority file to which an identifier belongs
            announce: Tells for which identifiers there is another name
            logger: For errors
        """
        self._records = records
        self._prefixes = prefixes
        self._fetch = fetch
        self._announce = announce
        self._logger = logger
        self._wake = threading.Event()
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._run, name="authorities", daemon=True)

    def start(self) -> None:
        """Start the thread."""
        self._thread.start()

    def stop(self) -> None:
        """Stop after the present request."""
        self._stopped.set()
        self._wake.set()
        self._thread.join(timeout=5)

    def wake(self) -> None:
        """There is something to fetch."""
        self._wake.set()

    def _run(self) -> None:
        while not self._stopped.is_set():
            self._wake.clear()
            try:
                self._fetch_all()
            except Exception:
                self._logger.exception("Cannot fetch names")
            self._wake.wait(IDLE)

    def _fetch_all(self) -> None:
        changed: list[str] = []
        announced = time.monotonic()
        try:
            while not self._stopped.is_set() and (pid := self._records.next(self._prefixes())):
                if self._fetch_one(pid):
                    changed.append(pid)
                if changed and (len(changed) >= ANNOUNCE_AT or time.monotonic() - announced > ANNOUNCE_EVERY):
                    self._announce(tuple(changed))
                    changed, announced = [], time.monotonic()
        finally:
            if changed and not self._stopped.is_set():
                self._announce(tuple(changed))

    def _fetch_one(self, pid: str) -> bool:
        """Returns whether there is another name, or other facts."""
        try:
            return self._records.put(self._fetch(pid), complete=True)
        except (NotFound, ValidationError):
            self._records.miss(pid)
        except ServiceUnavailable as error:
            self._logger.warning("%s", error)
            self._records.retry_later(pid)
            self._stopped.wait(PAUSE)
        return False
