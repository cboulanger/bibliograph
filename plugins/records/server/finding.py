"""Looks up many publications, without asking a database faster than it allows."""

import threading
import time
from collections import defaultdict
from collections.abc import Callable, Sequence

from bibliograph.plugin_api import (
    FoundItem,
    Item,
    ItemSource,
    RecordDatabase,
    RecordFinder,
    RecordKeeper,
    RecordSuggestion,
    Schema,
    ServiceUnavailable,
    title_of,
)
from pydantic import ValidationError
from reference_matching import Match

from .many import Search
from .searching import can_look_up, look_up, plain

SHOWN_CREATORS = 3
SUGGESTED = 5
"""Records of one database, the best ones"""


class _Turn:
    """Requests to one database wait here for each other."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.free_at = 0.0


class Finder(RecordFinder):
    """Asks the databases that have a tick in the settings."""

    def __init__(self, sources: Callable[[], Sequence[ItemSource]]):
        """
        Args:
            sources: Returns the databases that may be asked, in the order of the administrator
        """
        self._sources = sources
        self._turns: defaultdict[str, _Turn] = defaultdict(_Turn)

    def databases(self) -> Sequence[RecordDatabase]:
        return [RecordDatabase(id=source.id, label=source.label) for source in self._sources()]

    def can_find(self, item: Item, schema: Schema) -> bool:
        return can_look_up(item, schema)

    def find(self, database: str, item: Item, schema: Schema) -> list[RecordSuggestion]:
        source = next((each for each in self._sources() if each.id == database), None)
        if source is None:
            raise ServiceUnavailable(f"The database '{database}' was switched off")
        turn = self._turns[database]
        with turn.lock:
            time.sleep(max(0.0, turn.free_at - time.monotonic()))
            try:
                records = look_up(source, item, schema)
            except ValidationError as error:
                raise unreadable(source) from error
            finally:
                turn.free_at = time.monotonic() + source.pace
        return [_suggestion(found, fits) for found, fits in records[:SUGGESTED]]

    def find_all(
        self,
        items: Sequence[Item],
        schema: Schema,
        keeper: RecordKeeper,
        stopped: threading.Event,
        progress: Callable[[int], None],
    ) -> list[str]:
        return Search(self, schema, keeper, stopped, progress).run(items)


def unreadable(source: ItemSource) -> ServiceUnavailable:
    """The error if a database answers with something else than expected."""
    return ServiceUnavailable(f"The answer of {source.label} cannot be read")


def names_of(found: FoundItem) -> str:
    """The first persons of a record."""
    names = [creator.family for creator in found.item.creators or []]
    return ", ".join(names[:SHOWN_CREATORS]) + (" et al." if len(names) > SHOWN_CREATORS else "")


def details_of(found: FoundItem) -> str:
    """What distinguishes editions."""
    fields = found.item.fields
    details = [fields.get(name, "") for name in ("publicationTitle", "edition", "place", "publisher")]
    return ", ".join(filter(None, details))


def _suggestion(found: FoundItem, fits: Match) -> RecordSuggestion:
    return RecordSuggestion(
        address=found.record,
        page=found.url,
        item=found.item,
        creators=names_of(found),
        title=plain(title_of(found.item)),
        date=found.item.fields.get("date", ""),
        details=details_of(found),
        is_certain=fits is Match.CERTAIN,
        is_other_edition=fits is Match.OTHER_EDITION,
    )
