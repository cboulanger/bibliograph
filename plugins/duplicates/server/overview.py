"""All items of a library that have duplicates in it."""

import threading
from collections import defaultdict
from collections.abc import Collection, Iterable
from itertools import batched

from bibliograph.plugin_api import DIFFERENT_FROM, ItemSet, LibraryContent, PublicationIndexes, User, related
from reference_matching import Index, Match

BATCH_SIZE = 500
"""So many items are compared at once. In between, others can use the index"""


class _Known:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.version = 0
        self.similar: defaultdict[str, set[str]] = defaultdict(set)
        """The items that look like an item, by its key"""
        self.different: dict[str, set[str]] = {}
        """Those that are not the same, according to the relations of an item"""


class DuplicateItems(ItemSet):
    """Remembers which items look the same, and compares only those again that have changed.

    In contrast to the page of an item, items in other libraries do not count. Other editions count nowhere.
    """

    id = "duplicates"

    def __init__(self, indexes: PublicationIndexes) -> None:
        self._indexes = indexes
        self._known: defaultdict[str, _Known] = defaultdict(_Known)

    def keys(self, library: str, content: LibraryContent, user: User | None) -> Collection[str]:
        known = self._known[library]
        with known.lock:
            changes = content.changes(known.version)
            changed = [*changes.items, *changes.deleted_items]
            for key in changed:
                for other in known.similar.pop(key, ()):
                    known.similar[other].discard(key)
                known.different.pop(key, None)
            for keys in batched(changed, BATCH_SIZE, strict=False):
                self._compare(library, content, known, keys)
            known.version = changes.version
            return {
                key
                for key, others in known.similar.items()
                if any(
                    other not in known.different.get(key, ()) and key not in known.different.get(other, ())
                    for other in others
                )
            }

    def forget(self, library: str) -> None:
        """Compare all items again the next time."""
        self._known.pop(library, None)

    def _compare(self, library: str, content: LibraryContent, known: _Known, keys: Iterable[str]) -> None:
        def run(index: Index) -> dict[str, list[str]]:
            return {
                key: [each.key for each in index.duplicates(key) if each.match is not Match.OTHER_EDITION]
                for key in keys
            }

        concerned: set[str] = set()
        for key, others in self._indexes.use(library, content, run).items():
            for other in others:
                known.similar[key].add(other)
                known.similar[other].add(key)
                concerned |= {key, other}
        for item in content.get(sorted(concerned - known.different.keys())):
            places = related(item.statements, library, DIFFERENT_FROM)
            known.different[item.key] = {place.key for place in places if place.library == library}
