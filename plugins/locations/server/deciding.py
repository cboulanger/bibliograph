"""Finds out for a field which of several copies has the value that all should have.

Nothing here asks a library or the database, so the rules can be tested alone. They are tried in this order, and the first that
fits counts:

1. A value that is linked with an authority file is better than plain text.
2. The value that was changed last, if nobody has changed another copy without knowing it.
3. The same if the last change has removed the value.
4. The only value, if the others have none.
5. The value that contains all others.
6. Otherwise, the user has to choose.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import NamedTuple

from bibliograph.plugin_api import (
    CREATORS_PART,
    TYPE_PART,
    Candidate,
    ComparedPart,
    Creator,
    new_pids,
    parts_of,
    sort_text,
)

Seen = Mapping[str, int]
"""Which changes of each copy a value takes into account, by the place of the copy. This is a version vector"""

_SEPARATORS = re.compile(r"[\W_]+")


class Reason(StrEnum):
    """Why a value is suggested, or why none is."""

    LINKED = "linked"
    NEWEST = "newest"
    REMOVED = "removed"
    MISSING = "missing"
    """The others have none"""
    COMPLETE = "complete"
    CHANGED_TWICE = "changed_twice"
    """Several copies were changed independently"""
    OTHER_ENTRIES = "other_entries"
    """The names are linked with different entries of the same authority file"""
    DIFFERENT = "different"


NEEDS_CHOICE = frozenset({Reason.CHANGED_TWICE, Reason.OTHER_ENTRIES, Reason.DIFFERENT})


class Name(NamedTuple):
    """A text that can stand for entries of authority files."""

    family: str
    """Or the whole text"""
    given: str = ""
    role: str = ""
    pids: tuple[str, ...] = ()
    entity: str = ""
    """The name that belongs to the identifiers"""

    @property
    def text(self) -> str:
        """The printed name in one line."""
        return f"{self.family}, {self.given}" if self.given else self.family


@dataclass(frozen=True)
class Cell:
    """What a copy has in a field."""

    names: tuple[Name, ...]
    """The persons, or one text. Empty: there is no value"""
    can_link: bool

    @property
    def printed(self) -> tuple[tuple[str, str, str], ...]:
        """The value without the links."""
        return tuple((each.role, each.family, each.given) for each in self.names)

    @property
    def is_linked(self) -> bool:
        """Whether a name in it is linked."""
        return any(each.pids for each in self.names)

    def equals(self, other: "Cell") -> bool:
        """Whether nothing has to change. A library that cannot store links does not lack them."""
        if self.printed != other.printed:
            return False
        return not (self.can_link and other.can_link) or _pids(self) == _pids(other)


def _pids(cell: Cell) -> list[frozenset[str]]:
    return [frozenset(each.pids) for each in cell.names]


@dataclass(frozen=True)
class Decision:
    """What to do about a field in which copies differ."""

    part: ComparedPart
    cells: Mapping[int, Cell]
    """By the number of the copy. Those that cannot have the field are missing"""
    reason: Reason
    suggested: int | None = None
    """Number of the copy with the best value"""
    is_clear: bool = False
    """Whether the value can be taken over without a user who looks at it"""
    newer: int | None = None
    """Number of a copy with plain text that is newer than the linked value"""

    def outdated(self) -> list[int]:
        """The copies that would change if the suggestion is followed, or all if there is none."""
        if self.suggested is None:
            return list(self.cells)
        wanted = combined(self.cells, self.suggested)
        return [number for number, cell in self.cells.items() if not cell.equals(wanted)]


# Cells


def common_parts(candidates: Sequence[Candidate]) -> list[ComparedPart]:
    """What copies have in common. What describes a single copy, such as its call number, is left out."""
    return [part for part in parts_of(candidates) if not part.library]


def cells_of(part: ComparedPart, candidates: Sequence[Candidate]) -> dict[int, Cell]:
    """What the copies have in a field, by their number. Those whose type has no such field are left out."""
    found = {}
    roles = [set(info.creators) for each in candidates if (info := each.schema.types.get(each.item.type))]
    known = set.intersection(*roles) if roles else set()
    for number, each in enumerate(candidates):
        cell = cell_of(part, each)
        if cell is None:
            continue
        if part.name == CREATORS_PART:
            # A role that not all libraries know cannot be the same everywhere
            names = tuple(name._replace(role=name.role if name.role in known else "") for name in cell.names)
            cell = Cell(names, cell.can_link)
        found[number] = cell
    return found


def cell_of(part: ComparedPart, candidate: Candidate) -> Cell | None:
    """What a copy has in a field, or None if its type has no such field."""
    item, schema = candidate.item, candidate.schema
    info = schema.types.get(item.type)
    if part.name == TYPE_PART:
        return Cell((Name(item.type),), can_link=False)
    if part.name == CREATORS_PART:
        if info and not info.creators and not item.creators:
            return None
        names = tuple(
            Name(each.family, each.given or "", each.role, tuple(each.pids), each.name if each.pids else "")
            for each in item.creators
        )
        return Cell(names, schema.identifiers)
    name = candidate.fields().get(part.name) or schema.field_for(item.type, part.name)
    if name is None:
        return None
    text = item.fields.get(name, "")
    field = schema.fields.get(name)
    links = tuple(item.pids.get(name, []))
    names = (Name(text, pids=links, entity=item.names.get(name, "")),) if text else ()
    return Cell(names, can_link=schema.identifiers and bool(field and field.names))


def combined(cells: Mapping[int, Cell], source: int) -> Cell:
    """The value of a copy, with the links that the same names have in other copies.

    If only the links tell it from another copy, and it has none, the user does not want them.
    """
    cell = cells[source]
    others = [each for number, each in cells.items() if number != source and each.is_linked]
    if not cell.names or (
        cell.can_link and not cell.is_linked and any(each.printed == cell.printed for each in others)
    ):
        return cell
    names = []
    for name in cell.names:
        pids = list(name.pids)
        for other in others:
            same = [each for each in other.names if _is_same(name, each) or set(name.pids) & set(each.pids)]
            if len(same) == 1:  # Otherwise, they could be two persons
                pids += new_pids([pid for pid in same[0].pids if pid not in pids], pids)
        names.append(name._replace(pids=tuple(pids)))
    return Cell(tuple(names), can_link=True)


def creators_of(cell: Cell, roles: Sequence[str], source: Sequence[Creator], own: Sequence[Creator]) -> list[Creator]:
    """The persons of a value for another item.

    Args:
        cell: The value
        roles: Those that the type of the item has
        source: The persons from which the value was made
        own: Those that the item has now
    """
    present = {(each.family, each.given or ""): each.role for each in own}
    result = []
    for name, creator in zip(cell.names, source, strict=True):
        role = creator.role
        if role not in roles:
            role = present.get((name.family, name.given)) or (roles[0] if roles else role)
        result.append(Creator(role=role, family=creator.family, given=creator.given, pids=list(name.pids)))
    return result


# Rules


@dataclass
class _Version:
    """Copies with the same value."""

    numbers: list[int]
    cell: Cell
    seen: dict[str, int]


def join(seen: Iterable[Seen]) -> dict[str, int]:
    """What several copies have seen together."""
    result: dict[str, int] = {}
    for each in seen:
        for place, count in each.items():
            result[place] = max(result.get(place, 0), count)
    return result


def is_newer(one: Seen, other: Seen) -> bool:
    """Whether the first value takes into account all that the other does, and more."""
    return dict(one) != dict(other) and all(one.get(place, 0) >= count for place, count in other.items())


def same_values(cells: Mapping[int, Cell]) -> list[list[int]]:
    """The numbers of the copies, grouped by their value."""
    groups: list[list[int]] = []
    # Libraries without links come last, because their values can equal several others
    for number in sorted(cells, key=lambda each: (not cells[each].can_link, not cells[each].is_linked, each)):
        for group in groups:
            if cells[group[0]].equals(cells[number]):
                group.append(number)
                break
        else:
            groups.append([number])
    return groups


def decide(
    part: ComparedPart, cells: Mapping[int, Cell], seen: Mapping[int, Seen], places: Sequence[str]
) -> Decision | None:
    """Find the best value of a field, or return None if the copies do not differ.

    Args:
        part: The field
        cells: What the copies have there, by their number
        seen: Which changes their values take into account
        places: The names of the copies in `seen`
    """
    versions = [
        _Version(numbers, cells[numbers[0]], join(seen.get(each, {}) for each in numbers))
        for numbers in same_values(cells)
    ]
    if len(versions) < 2:
        return None

    def result(reason: Reason, best: _Version | None = None, *, clear: bool = False) -> Decision:
        return Decision(part, cells, reason, min(best.numbers) if best else None, clear)

    if part.name == TYPE_PART:
        return result(Reason.DIFFERENT)
    newest = next(
        (one for one in versions if all(one is other or is_newer(one.seen, other.seen) for other in versions)), None
    )
    if newest and not newest.cell.names:
        return result(Reason.REMOVED, newest)
    filled = [each for each in versions if each.cell.names]
    are_persons = part.name == CREATORS_PART
    linked = _prefer_linked(filled, are_persons=are_persons)
    if linked:
        reason, best, is_clear = linked
        decision = result(reason, best, clear=is_clear)
        plain = [each for each in filled if best and not each.cell.is_linked and is_newer(each.seen, best.seen)]
        return Decision(**{**decision.__dict__, "newer": min(plain[0].numbers)}) if plain else decision
    if newest:
        return result(Reason.NEWEST, newest, clear=True)
    if _are_independent(versions, places):
        return result(Reason.CHANGED_TWICE)
    if len(filled) == 1:
        return result(Reason.MISSING, filled[0], clear=True)
    complete = [
        one
        for one in filled
        if all(one is other or _contains(one.cell, other.cell, are_persons=are_persons) for other in filled)
    ]
    if len(complete) == 1:
        return result(Reason.COMPLETE, complete[0])
    return result(Reason.DIFFERENT)


def _are_independent(versions: Sequence[_Version], places: Sequence[str]) -> bool:
    """Whether copies that once had the same value were changed without knowledge of each other."""

    def knows(one: _Version, other: _Version) -> bool:
        return any(places[number] in one.seen for number in other.numbers)

    return any(
        knows(one, other)
        and knows(other, one)
        and not is_newer(one.seen, other.seen)
        and not is_newer(other.seen, one.seen)
        for index, one in enumerate(versions)
        for other in versions[index + 1 :]
    )


def _prefer_linked(versions: Sequence[_Version], *, are_persons: bool) -> tuple[Reason, _Version | None, bool] | None:
    """Rule 1: the reason, the best value, and whether it is clear. None if the rule does not fit."""
    linked = [each for each in versions if each.cell.is_linked]
    if len(versions) < 2 or not linked:
        return None
    first = linked[0]
    if are_persons and not all(_are_alike(first.cell, each.cell) for each in versions):
        return None  # Other persons
    if all(_pids(each.cell) == _pids(first.cell) for each in versions):
        return None  # Only the printed names differ
    for index, one in enumerate(linked):
        for other in linked[index + 1 :]:
            for left, right in zip(one.cell.names, other.cell.names, strict=True):
                if not left.pids or not right.pids or set(left.pids) & set(right.pids):
                    continue
                if len(new_pids(right.pids, left.pids)) < len(right.pids):
                    return Reason.OTHER_ENTRIES, None, False
                if not _is_same(left, right):
                    return Reason.DIFFERENT, None, False

    def links(version: _Version) -> int:
        return sum(len(each.pids) for each in version.cell.names)

    latest = [one for one in linked if all(one is other or is_newer(one.seen, other.seen) for other in linked)]
    best = latest[0] if latest else max(linked, key=links)
    are_same = all(
        _is_same(left, right) for each in versions for left, right in zip(best.cell.names, each.cell.names, strict=True)
    )
    return Reason.LINKED, best, are_same and not any(_has_unlinked(one, other) for one in versions for other in linked)


def _has_unlinked(one: _Version, other: _Version) -> bool:
    """Whether the newer value lacks links because somebody has removed them."""
    return (
        one.cell.can_link
        and is_newer(one.seen, other.seen)
        and any(set(right) - set(left) for left, right in zip(_pids(one.cell), _pids(other.cell), strict=True))
    )


# Names


def _words(text: str) -> list[str]:
    return _SEPARATORS.sub(" ", sort_text(text)).split()


def _is_same(one: Name, other: Name) -> bool:
    """Whether two printed names are the same, or one is the name of the entry with which the other is linked."""
    texts = [[_words(text) for text in (name.text, name.entity) if text] for name in (one, other)]
    return texts[0][0] == texts[1][0] or texts[0][0] in texts[1] or texts[1][0] in texts[0]


def _are_alike(one: Cell, other: Cell) -> bool:
    """Whether two lists have the same persons in the same order. Given names can be abbreviated."""
    return len(one.names) == len(other.names) and all(map(_is_alike, one.names, other.names))


def _is_alike(one: Name, other: Name) -> bool:
    if set(one.pids) & set(other.pids) or _is_same(one, other):
        return True
    return _words(one.family) == _words(other.family) and all(
        left.startswith(right) or right.startswith(left)
        for left, right in zip(_words(one.given), _words(other.given), strict=False)
    )


def _contains(one: Cell, other: Cell, *, are_persons: bool) -> bool:
    """Whether a value has everything that another one has."""
    if are_persons:
        left = list(one.names)
        for name in other.names:
            match = next((each for each in left if _is_alike(each, name) and len(each.text) >= len(name.text)), None)
            if match is None:
                return False
            left.remove(match)
        return True
    text, part = (" ".join(_words(cell.names[0].text)) for cell in (one, other))
    # Whole words, so that volume 15 does not contain volume 5
    return bool(part) and f" {part} " in f" {text} "
