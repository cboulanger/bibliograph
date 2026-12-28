"""Recognizes publications among the items of a library."""

import threading
from collections import defaultdict
from collections.abc import Callable
from itertools import batched

from bibliograph.plugin_api import Item, LibraryContent, Schema, describe, ids_of
from reference_matching import Index, Work

BATCH_SIZE = 500


def work_of(item: Item, schema: Schema) -> Work:
    """What is needed to compare an item with others."""
    _, year, title = describe(item, schema)
    author = item.creators[0].family if item.creators else ""
    return Work(tuple(ids_of(item, schema)), title, author, year)


class _Known:
    def __init__(self) -> None:
        self.index = Index()
        self.version = 0
        self.lock = threading.Lock()


class Indexes:
    """One index for each library that was needed. They follow the changes of the libraries."""

    def __init__(self) -> None:
        self._known: defaultdict[str, _Known] = defaultdict(_Known)

    def use[T](self, library: str, content: LibraryContent, run: Callable[[Index], T]) -> T:
        """Call a function with the index of a library as it is now. Nobody else can use this index in the meantime.

        Args:
            library: ID of the library
            content: Its content
            run: Must not keep the index
        """
        known = self._known[library]
        with known.lock:
            changes = content.changes(known.version)
            for key in changes.deleted_items:
                known.index.remove(key)
            for keys in batched(changes.items, BATCH_SIZE, strict=False):
                items = {item.key: item for item in content.get(keys)}
                for key in keys:
                    item = items.get(key)
                    if item is None or item.parent or item.trashed:
                        known.index.remove(key)
                    else:
                        known.index.put(key, work_of(item, content.schema))
            known.version = changes.version
            return run(known.index)

    def forget(self, library: str) -> None:
        """Read a library again from the beginning the next time."""
        self._known.pop(library, None)
