"""Looks up many publications, several at the same time."""

import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor

from bibliograph.plugin_api import (
    BibliographError,
    Item,
    RecordDatabase,
    RecordFinder,
    RecordKeeper,
    RecordSuggestion,
    Schema,
)

WORKERS = 4
"""Publications that are looked up at the same time. Each database still answers only one request at a time"""
PAUSE = 3.0
"""Seconds until a database that has not answered is asked again"""
MAX_FAILURES = 3
"""Publications in a row for which a database has not answered. Then it is asked no more"""


class _Stopped(Exception):
    """The user has cancelled the job."""


class Search:
    """One run."""

    def __init__(
        self,
        finder: RecordFinder,
        schema: Schema,
        keeper: RecordKeeper,
        stopped: threading.Event,
        progress: Callable[[int], None],
    ):
        self._finder = finder
        self._schema = schema
        self._keeper = keeper
        self._stopped = stopped
        self._progress = progress
        self._databases = finder.databases()
        self._failures: dict[str, int] = {}
        self._lock = threading.Lock()
        self._done = 0
        self._problems: dict[str, str] = {}
        """The last message for each database that has not answered for a publication"""

    def run(self, items: Sequence[Item]) -> list[str]:
        """See `RecordFinder.find_all`."""
        with ThreadPoolExecutor(WORKERS, thread_name_prefix="find-records") as pool:
            futures = [pool.submit(self._look_up, item) for item in items]
            try:
                for future in futures:
                    future.result()
            except _Stopped:
                pass
            except BaseException:
                # The others stop before their next request
                self._stopped.set()
                raise
        return list(self._problems.values())

    def _look_up(self, item: Item) -> None:
        """Ask one database after the other, until one has a certain match."""
        known = self._keeper.known(item.key)
        for database in self._databases:
            if self._stopped.is_set():
                raise _Stopped
            found = known.get(database.id)
            if found is None:
                found = self._ask(database, item)
                if found is None:
                    continue
                self._keeper.remember(item.key, database, found)
            certain = next((each for each in found if each.is_certain), None)
            if certain and self._keeper.accept(item.key, database, certain):
                break
        with self._lock:
            self._done += 1
            self._progress(self._done)

    def _ask(self, database: RecordDatabase, item: Item) -> list[RecordSuggestion] | None:
        """What a database has, or None if it does not answer."""
        if self._failures.get(database.id, 0) >= MAX_FAILURES:
            return None
        try:
            found = self._try(database, item)
        except BibliographError as error:
            with self._lock:
                self._failures[database.id] = self._failures.get(database.id, 0) + 1
                self._problems[database.id] = error.message
            return None
        with self._lock:
            if self._failures.get(database.id, 0) < MAX_FAILURES:
                self._failures[database.id] = 0
        return found

    def _try(self, database: RecordDatabase, item: Item) -> list[RecordSuggestion]:
        try:
            return self._finder.find(database.id, item, self._schema)
        except BibliographError:
            # Some databases answer with an error for some seconds from time to time
            if self._stopped.wait(PAUSE):
                raise _Stopped from None
            return self._finder.find(database.id, item, self._schema)
