"""What the page "Duplicates" of the editor shows: items that describe the same publication, in all libraries of the user."""

from typing import Annotated

from bibliograph.plugin_api import (
    LOCAL,
    CurrentUser,
    Former,
    InvalidRequest,
    ItemQuery,
    ItemSet,
    LibraryDeleted,
    LibraryRestored,
    LibraryStore,
    Permission,
    Place,
    PublicationIndexes,
    User,
    UserLibraries,
    get,
    on,
    post,
    provides,
    restore_items,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field

from .finding import Duplicates, Finder, mark
from .merging import Comparison, Merged, Merger, Wanted
from .overview import DuplicateItems

MAX_MARKED = 100
MAX_MERGED = 20
MAX_FORMER = 10_000


class ItemPlace(BaseModel):
    """An item in one of the libraries."""

    library: str
    key: str


class Difference(BaseModel):
    """What a user has decided about items that look the same as another one."""

    items: Annotated[list[ItemPlace], Field(min_length=1, max_length=MAX_MARKED)]
    are_different: bool
    """False: take back that they are not the same"""


class ItemsToCompare(BaseModel):
    """Items to compare with another one."""

    items: Annotated[list[ItemPlace], Field(min_length=1, max_length=MAX_MERGED - 1)]


class Separation(BaseModel):
    """What was changed by merging."""

    former: Annotated[list[Former], Field(max_length=MAX_FORMER)]
    """As it was returned"""


class Separated(BaseModel):
    """The result of undoing it."""

    failed: list[str]
    """What to call the items that stay as they are, because somebody has changed them since then"""


class NumberOfDuplicates(BaseModel):
    """How many items of a library have duplicates in it."""

    total: int | None
    """Null: it is not known, because there is no copy of the library here"""


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @provides(ItemSet)
    def items(self) -> ItemSet:
        """The table can show all items that have duplicates."""
        self._items = DuplicateItems(self.context.service(PublicationIndexes))
        return self._items

    @on(LibraryRestored)
    def forget_restored(self, event: LibraryRestored) -> None:
        """Items can have disappeared without a trace."""
        self._items.forget(event.library)

    @on(LibraryDeleted)
    def forget_deleted(self, event: LibraryDeleted) -> None:
        """A new library can have the same ID."""
        self._items.forget(event.library)

    @get("/libraries/{library}/duplicates", Permission.VIEW)
    def count_duplicates(self, library: str, user: CurrentUser) -> NumberOfDuplicates:
        """How many items the table shows with the query `among=duplicates`."""
        content = self.context.service(LibraryStore).open(library, user)
        if not content.can_read_all():
            return NumberOfDuplicates(total=None)
        return NumberOfDuplicates(total=content.find(ItemQuery(among=DuplicateItems.id, limit=1)).total)

    @get("/libraries/{library}/items/{key}/duplicates", Permission.VIEW)
    def list_duplicates(self, library: str, key: str, user: CurrentUser) -> Duplicates:
        """The items that could describe the same publication, in the libraries that the user can open."""
        return Finder(self._libraries(user, library), self.context.service(PublicationIndexes)).find(library, key)

    # The relation can be noted in the other library, so the rights are checked for each of them
    @post("/libraries/{library}/items/{key}/difference", Permission.VIEW, status_code=204)
    def mark_difference(self, library: str, key: str, difference: Difference, user: CurrentUser) -> None:
        """Note that items are not the same as this one, or take it back."""
        others = [Place(each.library, each.key) for each in difference.items]
        start = Place(library, key)
        mark(self._libraries(user, library), start, others, are_different=difference.are_different)

    @post("/libraries/{library}/items/{key}/comparison", Permission.VIEW)
    def compare_items(self, library: str, key: str, others: ItemsToCompare, user: CurrentUser) -> Comparison:
        """In which parts items differ from this one and from each other."""
        places = [Place(library, key), *(Place(each.library, each.key) for each in others.items)]
        return self._merger(user, library).compare(places)

    @post("/libraries/{library}/items/{key}/merger", Permission.EDIT)
    def merge_items(self, library: str, key: str, wanted: Wanted, user: CurrentUser) -> Merged:
        """Merge items with this one. UserLibraries that the user cannot change stay as they are."""
        if not 1 < len(wanted.items) <= MAX_MERGED or (wanted.items[0].library, wanted.items[0].key) != (library, key):
            raise InvalidRequest(f"State this item first, and at most {MAX_MERGED - 1} others")
        return self._merger(user, library).merge(wanted)

    # The right to edit is checked for each library
    @post("/libraries/{library}/separation", Permission.EDIT)
    def separate_items(self, library: str, separation: Separation, user: CurrentUser) -> Separated:
        """Undo a merger, except for items that somebody has changed since then."""
        return Separated(failed=restore_items(self._libraries(user, library), separation.former))

    def _merger(self, user: User, library: str) -> Merger:
        own = {each.id for each in self.context.libraries.list() if each.kind == LOCAL}
        return Merger(self._libraries(user, library), own)

    def _libraries(self, user: User, library: str) -> UserLibraries:
        """What the user can open, without the libraries that plugins keep for themselves, unless one of them is open."""
        hidden = {each.id for each in self.context.libraries.list() if each.admin_only and each.id != library}
        accesses = [each for each in self.context.access.libraries(user) if each.id not in hidden]
        return UserLibraries(self.context.service(LibraryStore), accesses, user)
