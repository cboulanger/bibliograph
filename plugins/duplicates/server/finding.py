"""Finds the items that describe the same publication as another one.

The package `reference-matching` compares them. Two relations of the items are respected: those that `owl:sameAs` connects
across libraries have been merged or copied already, and `owl:differentFrom` is what users have decided.
"""

from collections.abc import Iterable, Mapping
from enum import StrEnum

from bibliograph.plugin_api import (
    DIFFERENT_FROM,
    NO_PUBLICATIONS,
    SAME_AS,
    BibliographError,
    Forbidden,
    Item,
    ItemChange,
    Place,
    PublicationIndexes,
    ServiceUnavailable,
    Status,
    Target,
    UserLibraries,
    publication_of,
    related,
    relation,
    sort_text,
)
from pydantic import BaseModel
from reference_matching import Found, Match

MAX_ITEMS = 100
ATTEMPTS = 3
"""How often to try again if somebody changes an item at the same moment"""


class Group(StrEnum):
    """What users can do with an item that was found."""

    PROBABLE = "probable"
    POSSIBLE = "possible"
    OTHER_EDITION = "other_edition"
    LINKED = "linked"
    """It is in another library, and a relation says already that it is the same"""
    DIFFERENT = "different"
    """Somebody has decided that it is something else"""


_GROUPS = {Match.CERTAIN: Group.PROBABLE, Match.PROBABLE: Group.POSSIBLE, Match.OTHER_EDITION: Group.OTHER_EDITION}


class Duplicate(BaseModel):
    """An item that could describe the same publication."""

    item: Target
    """It always has the name of its library"""
    group: Group
    reason: str
    """See `reference_matching.Reason`"""
    kind: str
    """Kind of the identifier that the reason is about, such as `isbn`"""
    can_edit: bool
    """Whether the user can change the library of this item"""
    can_mark: bool
    """Whether the user can say, here or there, that the two are not the same, or take this back"""


class Duplicates(BaseModel):
    """What was found for an item."""

    entries: list[Duplicate]
    """Those in the library of the item first, then by library"""
    silent: list[str]
    """Names of libraries that did not answer"""
    not_searched: list[str]
    """Names of libraries of which there is no copy here"""
    more: bool
    """Whether there are more than `MAX_ITEMS`"""


class Finder:
    """Searches all libraries that a user can open."""

    def __init__(self, libraries: UserLibraries, indexes: PublicationIndexes):
        self._libraries = libraries
        self._indexes = indexes

    def find(self, library: str, key: str) -> Duplicates:
        """What could be the same as an item.

        Raises:
            NotFound: If there is no such item
        """
        start = Place(library, key)
        item = self._libraries.read(start)
        if item.parent or item.trashed or item.type in NO_PUBLICATIONS:
            return Duplicates(entries=[], silent=[], not_searched=[], more=False)
        found: dict[Place, tuple[Item, Found]] = {}
        not_searched: list[str] = []
        for each in self._libraries:
            try:
                if self._libraries.open(each).can_read_all():
                    found |= self._search(each, start, item)
                else:
                    not_searched.append(each)
            except BibliographError:
                if each == library:
                    raise
                self._libraries.give_up(each)
        linked = _connected(start, item, {place: other for place, (other, _) in found.items()})
        entries = [
            self._entry(start, item, place, other, match, place in linked) for place, (other, match) in found.items()
        ]
        order = list(Group)
        entries.sort(
            key=lambda each: (
                each.item.library != library,
                sort_text(each.item.library_name),
                each.item.library,
                order.index(each.group),
                sort_text(each.item.label),
            )
        )
        return Duplicates(
            entries=entries[:MAX_ITEMS],
            silent=self._libraries.silent_names(),
            not_searched=self._libraries.sorted_names(not_searched),
            more=len(entries) > MAX_ITEMS,
        )

    def _search(self, library: str, start: Place, item: Item) -> dict[Place, tuple[Item, Found]]:
        content = self._libraries.open(library)
        work = publication_of(item, self._libraries.open(start.library).schema)
        but_not = [start.key] if library == start.library else []
        # One more, to know whether there are more
        found = self._indexes.use(library, content, lambda index: index.matches(work, but_not))[: MAX_ITEMS + 1]
        items = {each.key: each for each in content.get([each.key for each in found])}
        return {Place(library, each.key): (items[each.key], each) for each in found if each.key in items}

    def _entry(self, start: Place, item: Item, place: Place, other: Item, found: Found, is_linked: bool) -> Duplicate:
        is_different = place in related(item.statements, start.library, DIFFERENT_FROM) or start in related(
            other.statements, place.library, DIFFERENT_FROM
        )
        # Copies in the same library can still be merged
        is_linked = is_linked and place.library != start.library
        group = Group.DIFFERENT if is_different else Group.LINKED if is_linked else _GROUPS[found.match]
        return Duplicate(
            item=self._libraries.describe(place.library, other),
            group=group,
            reason=found.reason.value,
            kind=found.kind,
            can_edit=self._libraries.can_edit(place.library),
            can_mark=self._libraries.can_relate(start.library) or self._libraries.can_relate(place.library),
        )


def _connected(start: Place, item: Item, others: Mapping[Place, Item]) -> set[Place]:
    """Which of the items the relation "is the same as" connects with the first one, also through others of them."""
    neighbours: dict[Place, set[Place]] = {}
    for place, each in [(start, item), *others.items()]:
        for other in related(each.statements, place.library, SAME_AS):
            neighbours.setdefault(place, set()).add(other)
            neighbours.setdefault(other, set()).add(place)
    connected = {start}
    waiting = [start]
    while waiting:
        new = neighbours.get(waiting.pop(), set()) - connected
        connected |= new
        waiting += new
    return connected - {start}


def mark(libraries: UserLibraries, start: Place, others: Iterable[Place], *, are_different: bool) -> None:
    """Note that items are not the same as another one, or take this back.

    The first item gets the relation. If the user cannot change it, the others do.

    Raises:
        Forbidden: If the user can change neither of the two
        NotFound: If an item does not exist
        ServiceUnavailable: If a library does not accept the change
    """
    wanted = {other: libraries.read(other) for other in others}
    libraries.read(start)
    changes: dict[Place, set[Place]] = {}
    for other, item in wanted.items():
        if are_different:
            place = next((each for each in (start, other) if libraries.can_relate(each.library)), None)
            places = [place] if place else []
        else:
            here = other in related(libraries.read(start).statements, start.library, DIFFERENT_FROM)
            there = start in related(item.statements, other.library, DIFFERENT_FROM)
            places = [each for each, has in ((start, here), (other, there)) if has]
            if any(not libraries.can_relate(each.library) for each in places):
                raise Forbidden("The library in which this was noted cannot be changed by you")
        if are_different and not places:
            raise Forbidden("You can change neither of the two libraries")
        for each in places:
            changes.setdefault(each, set()).add(other if each == start else start)
    for place, targets in changes.items():
        _change(libraries, place, targets, are_different=are_different)


def _change(libraries: UserLibraries, place: Place, targets: set[Place], *, are_different: bool) -> None:
    for _ in range(ATTEMPTS):
        item = libraries.read(place)
        kept = [
            each
            for each in item.statements
            if not (
                each.predicate == DIFFERENT_FROM
                and Place.of(each.object, place.library) in targets
                and not each.subject
            )
        ]
        added = [relation(DIFFERENT_FROM, each, place.library) for each in sorted(targets)] if are_different else []
        change = ItemChange(key=item.key, version=item.version, statements=[*kept, *added])
        [result] = libraries.open(place.library).save([change])
        if result.status is Status.SAVED:
            return
        if result.status is not Status.CONFLICT:
            break
    raise ServiceUnavailable(result.message or "The item could not be changed")
