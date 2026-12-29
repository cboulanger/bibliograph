"""Recognizes publications among the items of a library."""

import threading
from collections import defaultdict
from collections.abc import Callable
from itertools import batched

from bibliograph.plugin_api import NO_PUBLICATIONS, Item, LibraryContent, PublicationIndexes, publication_of
from reference_matching import Index

BATCH_SIZE = 500


class _Known:
    def __init__(self) -> None:
        self.index = Index()
        self.version = 0
        self.lock = threading.Lock()


class Indexes(PublicationIndexes):
    """Keeps the indexes in memory."""

    def __init__(self) -> None:
        self._known: defaultdict[str, _Known] = defaultdict(_Known)

    def use[T](self, library: str, content: LibraryContent, run: Callable[[Index], T]) -> T:
        known = self._known[library]
        with known.lock:
            changes = content.changes(known.version)
            for key in changes.deleted_items:
                known.index.remove(key)
            for keys in batched(changes.items, BATCH_SIZE, strict=False):
                items = {item.key: item for item in content.get(keys)}
                for key in keys:
                    item = items.get(key)
                    if item and _is_publication(item):
                        known.index.put(key, publication_of(item, content.schema))
                    else:
                        known.index.remove(key)
            known.version = changes.version
            return run(known.index)

    def forget(self, library: str) -> None:
        self._known.pop(library, None)


def _is_publication(item: Item) -> bool:
    return not item.parent and not item.trashed and item.type not in NO_PUBLICATIONS
