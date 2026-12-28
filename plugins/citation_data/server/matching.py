"""Recognizes the publications of a service among the items of a library."""

from collections.abc import Callable, Iterable, Sequence
from itertools import batched

from bibliograph.plugin_api import (
    Item,
    ItemQuery,
    LibraryContent,
    ids_of,
)

BATCH_SIZE = 500


class Known:
    """The items of a library, by the identifiers of their publications."""

    def __init__(self, content: LibraryContent, check: Callable[[], None]):
        """
        Args:
            content: The library
            check: Called again and again. It can raise an error to stop
        """
        self._content = content
        self._keys: dict[str, str] = {}
        for keys in batched(content.find_keys(ItemQuery()), BATCH_SIZE, strict=False):
            check()
            for item in content.get(keys):
                for identifier in ids_of(item, content.schema):
                    self._keys.setdefault(identifier, item.key)

    def find(self, identifiers: Iterable[str]) -> str | None:
        """The key of the item with one of these identifiers. If several items have it, the first one."""
        return next((self._keys[each] for each in identifiers if each in self._keys), None)

    def items(self, keys: Sequence[str]) -> dict[str, Item]:
        """Items by key."""
        return {item.key: item for part in batched(keys, BATCH_SIZE, strict=False) for item in self._content.get(part)}
