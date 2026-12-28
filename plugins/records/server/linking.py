"""Links many items of a library with their records."""

import threading
from collections.abc import Callable, Mapping

from bibliograph.plugin_api import (
    SAME_RECORD,
    Item,
    ItemChange,
    LibraryContent,
    ObjectKind,
    RecordDatabase,
    RecordKeeper,
    RecordSuggestion,
    Statement,
    Status,
)

ATTEMPTS = 3
"""How often a change is tried again if somebody else was faster"""


def is_link(statement: Statement) -> bool:
    """Whether a statement links its item with a record."""
    return statement.predicate == SAME_RECORD and statement.kind is ObjectKind.IRI and not statement.subject


class Linker(RecordKeeper):
    """Adds links for certain matches, and remembers which items have other records. Nothing else changes in the library."""

    def __init__(self, content: Callable[[], LibraryContent]):
        """
        Args:
            content: Opens the library
        """
        self._content = content
        self._lock = threading.Lock()
        self.linked: set[str] = set()
        self.suggested: set[str] = set()
        """Items with records that could be right. Some of them can be linked too"""

    def known(self, key: str) -> Mapping[str, list[RecordSuggestion]]:
        return {}

    def remember(self, key: str, database: RecordDatabase, found: list[RecordSuggestion]) -> None:
        if found:
            with self._lock:
                self.suggested.add(key)

    def accept(self, key: str, database: RecordDatabase, suggestion: RecordSuggestion) -> bool:
        link = Statement(predicate=SAME_RECORD, kind=ObjectKind.IRI, object=suggestion.address)
        for _ in range(ATTEMPTS):
            content = self._content()
            item: Item | None = next(iter(content.get([key])), None)
            if item is None:
                return False
            if not any(is_link(each) and each.object == link.object for each in item.statements):
                change = ItemChange(key=key, version=item.version, statements=[*item.statements, link])
                [result] = content.save([change])
                if result.status is Status.CONFLICT:
                    continue
                if result.status is not Status.SAVED:
                    return False
            with self._lock:
                self.linked.add(key)
            return True
        return False
