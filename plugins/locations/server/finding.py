"""Finds the items that are the same as another one, and the folders that contain them.

Two items are the same if the relation `owl:sameAs` connects them, also through others and in both directions. Titles and
identifiers are not compared.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from bibliograph.plugin_api import (
    SAME_AS,
    BibliographError,
    Folder,
    Item,
    NotFound,
    ObjectKind,
    Place,
    Target,
    TargetState,
    UserLibraries,
    sort_text,
)
from pydantic import BaseModel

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


class FieldName(BaseModel):
    """What to call a field."""

    name: str
    labels: dict[str, str]
    """By language. Empty for the type and the persons"""


class State(BaseModel):
    """How the values of a copy compare with those of the others."""

    outdated: list[FieldName] = []
    """Another copy has a linked or newer value, or fills a gap"""
    differs: list[FieldName] = []
    """The user has to look at them"""


class Location(BaseModel):
    """An item with its folders."""

    item: Target
    """It always has the name of its library"""
    folders: list[list[PathPart]] = []
    """The way from the top to each folder that contains the item. It is empty for items in the trash"""
    link: Link
    through: str = ""
    """The library of the item that connects the two"""
    state: State | None = None
    """Null if there is nothing to compare it with"""


class Difference(BaseModel):
    """How the copies differ."""

    fields: int
    suggested: int
    """For how many of these fields there is a suggestion"""
    can_update: bool
    """Whether the user can change a copy that is outdated or differs"""
    left: list[FieldName] = []
    """Fields that somebody has left different"""
    can_leave: bool = False
    """Whether the user may compare them again"""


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
    difference: Difference | None = None
    """Null if there is nothing to compare"""


@dataclass
class Found:
    """An item that is the same as the one in question."""

    link: Link
    through: str = ""
    item: Item | None = None
    """None if it was deleted, or if its library does not answer"""


@dataclass
class Group:
    """An item and everything that is the same."""

    found: dict[Place, Found]
    """The item in question comes first"""
    outside: dict[str, None] = field(default_factory=dict)
    more: bool = False


class Finder:
    """Follows the relations through the libraries that a user can open."""

    def __init__(self, libraries: UserLibraries):
        self._libraries = libraries

    def find(self, start: Place) -> Group:
        """The copies of an item.

        Raises:
            NotFound: If there is no such item
        """
        # An error of this library is not hidden
        items = self._libraries.open(start.library).get([start.key])
        if not items:
            raise NotFound("This item does not exist any more")
        group = Group({start: Found(Link.OWN, "", items[0])})
        found = group.found
        step = [start]
        while step and not group.more:
            following: dict[Place, Found] = {}
            for place, other, is_outgoing in self._neighbours(step, group):
                if other in found or other in following:
                    continue
                if place == start:
                    following[other] = Found(Link.OUTGOING if is_outgoing else Link.INCOMING)
                else:
                    following[other] = Found(Link.THROUGH, self._libraries.name(place.library))
            group.more = len(found) + len(following) > MAX_ITEMS
            added = dict(list(following.items())[: MAX_ITEMS - len(found)])
            self._read(added)
            found |= added
            step = list(added)  # Copies of the same item belong together even if that was deleted
        return group

    def describe(self, group: Group) -> Locations:
        """What the page shows of the copies."""
        entries = [entry for place, each in group.found.items() if (entry := self._describe(place, each))]
        others = sorted(entries[1:], key=lambda each: (sort_text(each.item.library_name), sort_text(each.item.label)))
        return Locations(
            entries=[entries[0], *others],
            outside=list(group.outside),
            silent=self._libraries.silent_names(),
            more=group.more,
        )

    def _neighbours(self, step: Sequence[Place], group: Group) -> list[tuple[Place, Place, bool]]:
        """What is directly connected with some items: one of them, the other one, and whether the first has the relation.

        Args:
            step: The items, which have been read. Some do not exist any more
            group: All items that are known. Gets the addresses that belong to no library
        """
        pairs: list[tuple[Place, Place, bool]] = []
        for place in step:
            item = group.found[place].item
            for kind, value in _same(item) if item else []:
                if kind is ObjectKind.ITEM:
                    other = Place.of(value, place.library)
                    if other.library in self._libraries:
                        pairs.append((place, other, True))
                elif value.startswith(("http://", "https://")):
                    group.outside[value] = None
        wanted = set(step)
        for library in self._libraries:
            objects = [f"{place.library}/{place.key}" for place in step]
            objects += [place.key for place in step if place.library == library]
            for item in self._referring(library, objects):
                for kind, value in _same(item):
                    if kind is ObjectKind.ITEM and (target := Place.of(value, library)) in wanted:
                        pairs.append((target, Place(library, item.key), False))
        return pairs

    def _referring(self, library: str, objects: Sequence[str]) -> list[Item]:
        if self._libraries.is_silent(library):
            return []
        try:
            return self._libraries.open(library).referring(objects)
        except BibliographError:
            self._libraries.give_up(library)
            return []

    def _read(self, found: Mapping[Place, Found]) -> None:
        """Get the items of places that were found. Those that were deleted stay None."""
        by_library: dict[str, list[str]] = {}
        for place in found:
            by_library.setdefault(place.library, []).append(place.key)
        for library, keys in by_library.items():
            if self._libraries.is_silent(library):
                continue
            try:
                items = self._libraries.open(library).get(keys)
            except BibliographError:
                self._libraries.give_up(library)
                continue
            for item in items:
                found[Place(library, item.key)].item = item

    def _describe(self, place: Place, found: Found) -> Location | None:
        """An entry, or None if there is nothing to show."""
        if found.item is None:
            # Only the item in question can correct its relation to something that was deleted
            if found.link is not Link.OUTGOING or self._libraries.is_silent(place.library):
                return None
            name = self._libraries.name(place.library)
            missing = Target(state=TargetState.MISSING, library=place.library, library_name=name, key=place.key)
            return Location(item=missing, link=found.link)
        folders: list[Folder] = []
        if found.item.folders and not found.item.trashed:
            try:
                folders = self._libraries.open(place.library).folders()
            except BibliographError:
                self._libraries.give_up(place.library)
        return Location(
            item=self._libraries.describe(place.library, found.item),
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
