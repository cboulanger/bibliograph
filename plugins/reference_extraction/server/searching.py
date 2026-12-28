"""Looks up references in databases, several at the same time."""

import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor

from bibliograph.plugin_api import (
    BibliographError,
    Item,
    RecordDatabase,
    RecordFinder,
    RecordSuggestion,
    Schema,
)

from .records import Records

WORKERS = 4
"""References that are looked up at the same time. Each database still answers only one request at a time"""
PAUSE = 3.0
"""Seconds until a database that has not answered is asked again"""
MAX_FAILURES = 3
"""References in a row for which a database has not answered. Then it is asked no more"""


class Stopped(Exception):
    """The user has cancelled the job."""


class Search:
    """One run."""

    def __init__(
        self,
        records: Records,
        finder: RecordFinder,
        schema: Schema,
        stopped: threading.Event,
        progress: Callable[[int], None],
    ):
        """
        Args:
            records: Stores what is found
            finder: Asks the databases
            schema: Of the library with the entries
            stopped: Is set when the user has cancelled the job
            progress: Is called with the number of references that are done, from any thread
        """
        self._records = records
        self._finder = finder
        self._schema = schema
        self._stopped = stopped
        self._progress = progress
        self._databases = finder.databases()
        self._failures: dict[str, int] = {}
        self._lock = threading.Lock()
        self._done = 0
        self._problems: dict[str, str] = {}
        """The last message for each database that has not answered for a reference. This reference stays open"""
        self.changed: set[str] = set()
        """Entries that have got the data of a record"""

    def run(self, entries: Sequence[Item]) -> list[str]:
        """Look up some entries, and return messages about problems. What was found until an error is stored."""
        with ThreadPoolExecutor(WORKERS, thread_name_prefix="find-records") as pool:
            futures = [pool.submit(self._look_up, entry) for entry in entries]
            try:
                for future in futures:
                    future.result()
            except BaseException:
                # The others stop before their next request
                self._stopped.set()
                raise
        return list(self._problems.values())

    def _look_up(self, entry: Item) -> None:
        """Ask one database after the other, until one has a certain match."""
        known = self._records.known([entry.key])[entry.key]
        for database in self._databases:
            if self._stopped.is_set():
                raise Stopped
            found = known.found.get(database.id)
            if found is None:
                found = self._ask(database, entry)
                if found is None:
                    continue
                self._records.remember(entry.key, database.id, found)
            certain = next((each for each in found if each.is_certain and each.address not in known.rejected), None)
            if certain and (changed := self._records.accept(entry.key, database.label, certain)):
                with self._lock:
                    self.changed.add(changed)
                break
        with self._lock:
            self._done += 1
            self._progress(self._done)

    def _ask(self, database: RecordDatabase, entry: Item) -> list[RecordSuggestion] | None:
        """What a database has, or None if it does not answer."""
        if self._failures.get(database.id, 0) >= MAX_FAILURES:
            return None
        try:
            found = self._try(database, entry)
        except BibliographError as error:
            with self._lock:
                self._failures[database.id] = self._failures.get(database.id, 0) + 1
                self._problems[database.id] = error.message
            return None
        with self._lock:
            if self._failures.get(database.id, 0) < MAX_FAILURES:
                self._failures[database.id] = 0
        return found

    def _try(self, database: RecordDatabase, entry: Item) -> list[RecordSuggestion]:
        try:
            return self._finder.find(database.id, entry, self._schema)
        except BibliographError:
            # Some databases answer with an error for some seconds from time to time
            if self._stopped.wait(PAUSE):
                raise Stopped from None
            return self._finder.find(database.id, entry, self._schema)
