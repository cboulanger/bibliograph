"""Finds the items that are the same as another one, and the folders that contain them.

Two items are the same if the relation `owl:sameAs` connects them, also through others and in both directions. Titles and
identifiers are not compared.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import NamedTuple

from bibliograph.plugin_api import (
    BibliographError,
    Folder,
    Item,
    LibraryAccess,
    LibraryStore,
    LinkedItems,
    NotFound,
    ObjectKind,
    Target,
    TargetState,
    User,
    sort_text,
)
from pydantic import BaseModel

SAME_AS = "http://www.w3.org/2002/07/owl#sameAs"
MAX_ITEMS = 100
"""One wrong relation can connect very many items"""


class Link(StrEnum):
    """How an item is connected with the one in question."""

    OWN = "own"
    """It is the item in question"""
    OUTGOING = "outgoing"
    """The item in question has the relation"""
    INCOMING = "incoming"
    """The other item has the relation"""
    THROUGH = "through"
    """A third item connects them"""


class PathPart(BaseModel):
    """A folder on the way to another one."""

    key: str
    name: str


class Location(BaseModel):
    """An item with its folders."""

    item: Target
    """It always has the name of its library"""
    folders: list[list[PathPart]] = []
    """The way from the top to each folder that contains the item. It is empty for items in the trash"""
    link: Link
    through: str = ""
    """The library of the item that connects the two"""


class Locations(BaseModel):
    """Where an item is."""

    entries: list[Location]
    """The item in question comes first"""
    outside: list[str]
    """Addresses of the same item that belong to no library here"""
    silent: list[str]
    """Names of libraries that did not answer"""
    more: bool
    """Whether there are more than `MAX_ITEMS`"""


class _Place(NamedTuple):
    library: str
    key: str


@dataclass
class _Found:
    link: Link
    through: str
    item: Item | None = None


class Finder:
    """Follows the relations through the libraries that a user can open."""

    def __init__(self, store: LibraryStore, libraries: Iterable[LibraryAccess], user: User):
        self._store = store
        self._user = user
        self._accesses = {access.id: access for access in libraries}
        self._opened: dict[str, LinkedItems] = {}
        self._silent: set[str] = set()

    def find(self, library: str, key: str) -> Locations:
        """The places of an item.

        Raises:
            NotFound: If there is no such item
        """
        start = _Place(library, key)
        # An error of this library is not hidden
        own = LinkedItems(self._store, self._accesses.values(), self._user, library)
        self._opened[library] = own
        items = own.content.get([key])
        if not items:
            raise NotFound("This item does not exist any more")
        found = {start: _Found(Link.OWN, "", items[0])}
        outside: dict[str, None] = {}
        step = [start]
        more = False
        while step and not more:
            following: dict[_Place, _Found] = {}
            for place, other, is_outgoing in self._neighbours(step, found, outside):
                if other in found or other in following:
                    continue
                if place == start:
                    following[other] = _Found(Link.OUTGOING if is_outgoing else Link.INCOMING, "")
                else:
                    following[other] = _Found(Link.THROUGH, self._accesses[place.library].name)
            more = len(found) + len(following) > MAX_ITEMS
            added = dict(list(following.items())[: MAX_ITEMS - len(found)])
            self._read(added)
            found |= added
            step = list(added)  # Copies of the same item belong together even if that was deleted
        entries = [entry for place, each in found.items() if (entry := self._describe(place, each))]
        others = sorted(entries[1:], key=lambda each: (sort_text(each.item.library_name), sort_text(each.item.label)))
        names = sorted((self._accesses[each].name for each in self._silent), key=sort_text)
        return Locations(entries=[entries[0], *others], outside=list(outside), silent=names, more=more)

    def _neighbours(
        self, step: Sequence[_Place], found: Mapping[_Place, _Found], outside: dict[str, None]
    ) -> list[tuple[_Place, _Place, bool]]:
        """What is directly connected with some items: one of them, the other one, and whether the first has the relation.

        Args:
            step: The items, which have been read. Some do not exist any more
            found: All items that are known
            outside: Gets the addresses that belong to no library
        """
        pairs: list[tuple[_Place, _Place, bool]] = []
        for place in step:
            item = found[place].item
            for kind, value in _same(item) if item else []:
                if kind is ObjectKind.ITEM:
                    other = _place(value, place.library)
                    if other.library in self._accesses:
                        pairs.append((place, other, True))
                elif value.startswith(("http://", "https://")):
                    outside[value] = None
        wanted = set(step)
        for library in self._accesses:
            objects = [f"{place.library}/{place.key}" for place in step]
            objects += [place.key for place in step if place.library == library]
            for item in self._referring(library, objects):
                for kind, value in _same(item):
                    if kind is ObjectKind.ITEM and (target := _place(value, library)) in wanted:
                        pairs.append((target, _Place(library, item.key), False))
        return pairs

    def _open(self, library: str) -> LinkedItems | None:
        """A library, or None if it does not answer."""
        if library in self._silent:
            return None
        if library not in self._opened:
            try:
                self._opened[library] = LinkedItems(self._store, self._accesses.values(), self._user, library)
            except BibliographError:
                self._silent.add(library)
                return None
        return self._opened[library]

    def _referring(self, library: str, objects: Sequence[str]) -> list[Item]:
        linked = self._open(library)
        try:
            return linked.content.referring(objects) if linked else []
        except BibliographError:
            self._silent.add(library)
            return []

    def _read(self, found: Mapping[_Place, _Found]) -> None:
        """Get the items of places that were found. Those that were deleted stay None."""
        by_library: dict[str, list[str]] = {}
        for place in found:
            by_library.setdefault(place.library, []).append(place.key)
        for library, keys in by_library.items():
            linked = self._open(library)
            try:
                items = linked.content.get(keys) if linked else []
            except BibliographError:
                self._silent.add(library)
                continue
            for item in items:
                found[_Place(library, item.key)].item = item

    def _describe(self, place: _Place, found: _Found) -> Location | None:
        """An entry, or None if there is nothing to show."""
        name = self._accesses[place.library].name
        if found.item is None:
            # Only the item in question can correct its relation to something that was deleted
            if found.link is not Link.OUTGOING or place.library in self._silent:
                return None
            missing = Target(state=TargetState.MISSING, library=place.library, library_name=name, key=place.key)
            return Location(item=missing, link=found.link)
        linked = self._opened[place.library]
        folders: list[Folder] = []
        if found.item.folders and not found.item.trashed:
            try:
                folders = linked.content.folders()
            except BibliographError:
                self._silent.add(place.library)
        return Location(
            item=linked.item(found.item).model_copy(update={"library_name": name}),
            folders=paths(folders, found.item.folders),
            link=found.link,
            through=found.through,
        )


def paths(folders: Iterable[Folder], keys: Iterable[str]) -> list[list[PathPart]]:
    """The ways from the top to some folders, sorted by name. Folders that do not exist are left out."""
    by_key = {folder.key: folder for folder in folders}
    found = []
    for key in keys:
        path: list[PathPart] = []
        seen: set[str] = set()
        place: str | None = key
        # Other systems could have folders that contain each other
        while place and place in by_key and place not in seen:
            seen.add(place)
            path.insert(0, PathPart(key=place, name=by_key[place].name))
            place = by_key[place].parent
        if path:
            found.append(path)
    return sorted(found, key=lambda path: [sort_text(part.name) for part in path])


def _same(item: Item) -> list[tuple[ObjectKind, str]]:
    """What an item says to be the same as itself."""
    # A statement with a subject is about something else
    return [(each.kind, each.object) for each in item.statements if each.predicate == SAME_AS and not each.subject]


def _place(value: str, library: str) -> _Place:
    """The place of an item that a statement of an item in a library names."""
    own, _, key = value.rpartition("/")
    return _Place(own or library, key)
