"""What the page "Locations" of the editor shows: the folders of an item, and the same item in other libraries."""

import asyncio
import sqlite3
from collections.abc import Callable, Collection

from bibliograph.plugin_api import (
    NO_PUBLICATIONS,
    SAME_AS,
    BibliographError,
    Candidate,
    CurrentUser,
    File,
    Item,
    ItemQuery,
    ItemSet,
    JobContext,
    LibraryChanged,
    LibraryContent,
    LibraryDeleted,
    LibraryRestored,
    LibraryStore,
    Permission,
    Place,
    User,
    UserLibraries,
    get,
    job,
    migration,
    on,
    post,
    provides,
    related,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field, JsonValue

from .finding import Finder, Locations
from .many import Differences, ManyItems
from .notes import BATCH_SIZE, Notes, create_table
from .overview import Overview, create_tables
from .updating import Copies, FormerCopies, UpdatedCopies, Updater, WantedUpdate


class Restored(BaseModel):
    """The result of undoing an update."""

    failed: list[str]
    """What to call the copies that stay as they are, because somebody has changed them since then"""


class NumberOfItems(BaseModel):
    """How many items of a library have copies that differ."""

    total: int | None
    """Null: no item has copies, or it is not known, because there is no copy of the library here"""


class SelectedItems(BaseModel):
    """Items of a library."""

    items: list[str] = Field(min_length=1, max_length=20_000)


class WantedUpdates(SelectedItems):
    """How to update the copies of many items."""

    libraries: list[str] = Field(max_length=1000)
    """The libraries to change"""
    clear: bool = True
    """Take over linked, newer and missing values"""
    complete: bool = False
    """Take over more complete values"""


class UpdateJob(WantedUpdates):
    """The parameters of the job."""

    library: str
    username: str


class Started(BaseModel):
    """A job that was started. Events tell about its progress."""

    job: str


class DifferentItems(ItemSet):
    """For the table: all items whose copies differ."""

    id = "locations-different"

    def __init__(self, find: Callable[[str, User | None], Collection[str]]):
        self._find = find

    def keys(self, library: str, content: LibraryContent, user: User | None) -> Collection[str]:
        return self._find(library, user)


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @migration(File.APP, 1)
    def create_tables(self, connection: sqlite3.Connection) -> None:
        """What was noted about the copies."""
        create_table(connection)

    @migration(File.APP, 2)
    def create_tables_for_links(self, connection: sqlite3.Connection) -> None:
        """Which items are the same."""
        create_tables(connection)

    @provides(ItemSet)
    def different_items(self) -> ItemSet:
        """The table can show all items whose copies differ."""
        self._notes = Notes(self.context.database)
        self._overview = Overview(self.context.database, self._notes)
        return DifferentItems(self._find_different)

    def _find_different(self, library: str, user: User | None) -> Collection[str]:
        # Without a user, nobody could tell whose libraries count
        return self._overview.different(self._libraries(user), library) if user else ()

    # Following changes

    @on(LibraryChanged)
    def notice_change(self, event: LibraryChanged) -> None:
        """Note which copies have changed, because only now it is clear what their users knew."""
        known = set(self._notes.keys(event.library))
        keys = list(known) if event.many else list(event.items)
        if not keys:
            return
        opened: dict[str, LibraryContent] = {}
        for start in range(0, len(keys), BATCH_SIZE):
            batch = keys[start : start + BATCH_SIZE]
            try:
                items = self._open(event.library, opened).get(batch)
            except BibliographError:
                return  # The page compares again when it is opened
            self._notes.forget(event.library, (known & set(batch)) - {each.key for each in items})
            self._note(event.library, [each for each in items if each.key in known or _has_copies(each)], opened)

    def _note(self, library: str, items: list[Item], opened: dict[str, LibraryContent]) -> None:
        """Compare items with the notes, and with the copies to which they are related."""
        copies = {
            Place(library, item.key): related(item.statements, library, SAME_AS)
            for item in items
            if _can_be_compared(item)
        }
        candidates = {
            Place(library, item.key): Candidate(Place(library, item.key), item, self._open(library, opened).schema)
            for item in items
            if _can_be_compared(item)
        }
        wanted: dict[str, list[str]] = {}
        for place in sorted({each for others in copies.values() for each in others} - candidates.keys()):
            wanted.setdefault(place.library, []).append(place.key)
        for other, keys in wanted.items():
            try:
                content = self._open(other, opened)
                found = content.get(keys)
            except BibliographError:
                continue  # The library does not exist any more, or does not answer
            for item in found:
                if _can_be_compared(item):
                    candidates[Place(other, item.key)] = Candidate(Place(other, item.key), item, content.schema)
        self._notes.update(
            [
                [
                    candidates[place],
                    *(candidates[each] for each in sorted(others) if each in candidates and each != place),
                ]
                for place, others in copies.items()
            ]
        )

    def _open(self, library: str, opened: dict[str, LibraryContent]) -> LibraryContent:
        if library not in opened:
            opened[library] = self.context.service(LibraryStore).open(library, None)
        return opened[library]

    @on(LibraryRestored)
    def forget_restored(self, event: LibraryRestored) -> None:
        """The items are older now than what was noted."""
        self._notes.forget(event.library)
        self._overview.forget(event.library)

    @on(LibraryDeleted)
    def forget_deleted(self, event: LibraryDeleted) -> None:
        """A new library can have the same ID."""
        self._notes.forget(event.library)
        self._overview.forget(event.library)

    # Routes. The rights to other libraries are checked for each of them, so the present one needs not be editable

    @get("/libraries/{library}/items/{key}/locations", Permission.VIEW)
    def list_locations(self, library: str, key: str, user: CurrentUser) -> Locations:
        """The folders of the item, and of all items that are the same, in the libraries that the user can open."""
        libraries = self._libraries(user)
        finder = Finder(libraries)
        group = finder.find(Place(library, key))
        return Updater(libraries, self._notes).add_state(group, finder.describe(group))

    @get("/libraries/{library}/items/{key}/copies", Permission.VIEW)
    def compare_copies(self, library: str, key: str, user: CurrentUser) -> Copies:
        """In which fields the copies of an item differ, and which value is the best."""
        libraries = self._libraries(user)
        updater = Updater(libraries, self._notes)
        return updater.describe(updater.compare(Finder(libraries).find(Place(library, key))))

    @post("/libraries/{library}/items/{key}/update", Permission.VIEW)
    def update_copies(self, library: str, key: str, wanted: WantedUpdate, user: CurrentUser) -> UpdatedCopies:
        """Let copies of an item have the chosen values."""
        result = Updater(self._libraries(user), self._notes).update(Place(library, key), wanted)
        self._overview.forget_places(Place(each.library, each.key) for each in wanted.items)
        return result

    @post("/libraries/{library}/items/{key}/new-comparison", Permission.VIEW, status_code=204)
    def compare_again(self, library: str, key: str, user: CurrentUser) -> None:
        """Forget that the copies of an item shall stay different."""
        self._overview.forget_places(Updater(self._libraries(user), self._notes).compare_again(Place(library, key)))

    @post("/libraries/{library}/restoration", Permission.VIEW)
    def restore_copies(self, library: str, former: FormerCopies, user: CurrentUser) -> Restored:
        """Undo an update, except for copies that somebody has changed since then."""
        failed = Updater(self._libraries(user), self._notes).undo(former)
        self._overview.forget_places(Place(each.library, each.key) for each in former.notes)
        return Restored(failed=failed)

    # Many items

    @get("/libraries/{library}/different", Permission.VIEW)
    def count_different(self, library: str, user: CurrentUser) -> NumberOfItems:
        """How many items the table shows with the query `among=locations-different`."""
        content = self.context.service(LibraryStore).open(library, user)
        if not content.can_read_all() or not self._overview.find(self._libraries(user), library):
            return NumberOfItems(total=None)
        return NumberOfItems(total=content.find(ItemQuery(among=DifferentItems.id, limit=1)).total)

    @post("/libraries/{library}/differences", Permission.VIEW)
    def summarize_differences(self, library: str, selected: SelectedItems, user: CurrentUser) -> Differences:
        """How the copies of items differ, and in which libraries."""
        return self._many(user).summarize(library, selected.items)

    @post("/libraries/{library}/updates", Permission.VIEW)
    async def update_many(self, library: str, wanted: WantedUpdates, user: CurrentUser) -> Started:
        """Let the copies of many items have the best values, where it is clear which these are."""
        params = UpdateJob(**wanted.model_dump(), library=library, username=user.username)
        started = await self.context.submit_job("update", params, user)
        return Started(job=started.id)

    @job("update", resumable=True)
    async def update(self, context: JobContext, params: UpdateJob) -> JsonValue:
        """Update the copies. After a restart of the server, the job runs again and finds the rest."""
        # The rights can have changed if the job runs again. They are checked for each library
        user = self.context.access.find_user(params.username)
        result = await asyncio.to_thread(
            self._many(user).update,
            params.library,
            params.items,
            params.libraries,
            clear=params.clear,
            complete=params.complete,
            report=lambda done, total: context.report_threadsafe(done=done, total=total),
        )
        return result.model_dump(mode="json")

    def _many(self, user: User) -> ManyItems:
        return ManyItems(self._libraries(user), self._notes, self._overview)

    def _libraries(self, user: User) -> UserLibraries:
        return UserLibraries(self.context.service(LibraryStore), self.context.access.libraries(user), user)


def _has_copies(item: Item) -> bool:
    return any(each.predicate == SAME_AS and not each.subject for each in item.statements)


def _can_be_compared(item: Item) -> bool:
    return not item.trashed and not item.parent and item.type not in NO_PUBLICATIONS
