"""Compares the copies of an item, and lets all of them have the values that the user has chosen.

Nothing is changed without a user. Copies in other libraries can belong to other people, so the right to change them is checked for
each library.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from bibliograph.plugin_api import (
    CREATORS_PART,
    NO_PUBLICATIONS,
    TYPE_PART,
    BibliographError,
    Candidate,
    ComparedPart,
    ComparedValue,
    Conflict,
    Creator,
    Forbidden,
    Former,
    FormerValues,
    InvalidRequest,
    ItemChange,
    Place,
    Status,
    UserLibraries,
    copy_names,
    labels_of,
    restore_items,
    shown_value,
)
from pydantic import BaseModel, Field

from .deciding import NEEDS_CHOICE, Cell, Decision, Reason, cells_of, combined, common_parts, creators_of, decide
from .finding import Difference, FieldName, Finder, Group, Locations, State
from .notes import ItemNotes, Notes, name_of

MAX_FORMER = 1000


class ComparedCopy(BaseModel):
    """A copy in the comparison."""

    library: str
    library_name: str
    key: str
    version: int
    label: str
    can_edit: bool


class CopyValue(ComparedValue):
    """What a copy has in a line of the comparison."""

    exists: bool = True
    """False: its type has no such field"""


class CopyRow(BaseModel):
    """A field in which copies differ."""

    id: str
    name: str
    labels: dict[str, str]
    """By language"""
    values: list[CopyValue]
    """In the order of the copies. Those with the same `same_as` need no change if one of them is chosen"""
    changes: list[list[int]]
    """For each copy, the numbers of the copies that change if its value is chosen"""
    suggested: int | None
    """Number of the copy whose value is suggested"""
    reason: Reason
    newer: int | None
    """Number of a copy with plain text that is newer than the linked value"""


class Copies(BaseModel):
    """What the user has to know before updating."""

    items: list[ComparedCopy]
    rows: list[CopyRow]


class SeenCopy(BaseModel):
    """A copy as the user has seen it."""

    library: str
    key: str
    version: int


class WantedUpdate(BaseModel):
    """How to update copies."""

    items: list[SeenCopy] = Field(max_length=100)
    """All copies in the order of the comparison"""
    update: list[int] = Field(max_length=100)
    """The numbers of the copies to change"""
    choices: dict[str, int] = Field(default={}, max_length=1000)
    """The number of the copy whose value is right, by the ID of the row. Other fields stay as they are"""
    left: list[str] = Field(default=[], max_length=1000)
    """The IDs of rows in which the copies shall stay different"""


class FormerNotes(BaseModel):
    """What was noted about a copy before."""

    library: str
    key: str
    version: int
    """After updating"""
    notes: ItemNotes


class UpdatedCopies(BaseModel):
    """The result of updating, and what is needed to undo it."""

    updated: int
    problems: list[str]
    """Messages about libraries that could not be changed"""
    former: list[Former]
    notes: list[FormerNotes]


class FormerCopies(BaseModel):
    """What to restore."""

    former: list[Former] = Field(max_length=MAX_FORMER)
    notes: list[FormerNotes] = Field(max_length=MAX_FORMER)


@dataclass
class Comparison:
    """Copies with everything that is known about their differences."""

    candidates: list[Candidate]
    decisions: list[Decision]
    left: list[Decision]
    """Fields that shall stay different"""


class Updater:
    """Compares and updates the copies that a user can see."""

    def __init__(self, libraries: UserLibraries, notes: Notes):
        self._libraries = libraries
        self._notes = notes

    # Comparing

    def compare(self, group: Group) -> Comparison:
        """Compare the copies of an item, except those in the trash."""
        candidates = [
            Candidate(place, each.item, self._libraries.open(place.library).schema)
            for place, each in group.found.items()
            if each.item and not each.item.trashed and each.item.type not in NO_PUBLICATIONS and not each.item.parent
        ]
        if len(candidates) < 2:
            return Comparison(candidates, [], [])
        notes = self._notes.update([candidates])
        return comparison_of(candidates, notes)

    def add_state(self, group: Group, locations: Locations) -> Locations:
        """Add to the places of an item how its copies differ."""
        comparison = self.compare(group)
        candidates = comparison.candidates
        if len(candidates) < 2:
            return locations
        states = {each.place: State() for each in candidates}
        for decision in comparison.decisions:
            name = _name(decision.part, candidates)
            is_sure = decision.reason not in NEEDS_CHOICE and decision.reason is not Reason.COMPLETE
            for number in decision.outdated():
                state = states[candidates[number].place]
                (state.outdated if is_sure else state.differs).append(name)
        for entry in locations.entries:
            entry.state = states.get(Place(entry.item.library, entry.item.key))
        editable = [place for place in states if self._can_edit(place.library)]
        locations.difference = Difference(
            fields=len(comparison.decisions),
            suggested=sum(each.suggested is not None for each in comparison.decisions),
            can_update=any(states[place].outdated or states[place].differs for place in editable),
            left=[_name(each.part, candidates) for each in comparison.left],
            can_leave=bool(editable),
        )
        return locations

    def describe(self, comparison: Comparison) -> Copies:
        """The lines of the comparison for the user."""
        candidates = comparison.candidates
        if len(candidates) < 2:
            raise InvalidRequest("There are no other copies that you can see")
        return Copies(
            items=[self._compared(each) for each in candidates],
            rows=[_row(each, candidates) for each in comparison.decisions],
        )

    def _compared(self, candidate: Candidate) -> ComparedCopy:
        target = self._libraries.describe(candidate.library, candidate.item)
        return ComparedCopy(
            library=candidate.library,
            library_name=target.library_name,
            key=candidate.item.key,
            version=candidate.item.version,
            label=target.label,
            can_edit=self._can_edit(candidate.library),
        )

    def _can_edit(self, library: str) -> bool:
        try:
            return self._libraries.can_edit(library)
        except BibliographError:
            return False

    # Updating

    def update(self, start: Place, wanted: WantedUpdate) -> UpdatedCopies:
        """Let copies have the chosen values.

        Raises:
            Conflict: If somebody has changed a copy since the user has seen it. Then nothing is changed
            Forbidden: If the user can change none of the copies
            InvalidRequest: If there is no such copy
        """
        seen = {Place(each.library, each.key): each.version for each in wanted.items}
        numbers = range(len(wanted.items))
        if any(number not in numbers for number in (*wanted.update, *wanted.choices.values())):
            raise InvalidRequest("There is no such copy")
        for library in {place.library for place in seen}:
            if library in self._libraries and self._can_edit(library):
                self._libraries.open(library).refresh()
        comparison = self.compare(Finder(self._libraries).find(start))
        by_place = {each.place: each for each in comparison.candidates}
        if {place: each.item.version for place, each in by_place.items()} != seen:
            raise Conflict("Somebody else has changed one of the copies in the meantime")
        candidates = [by_place[place] for place in seen]
        if not any(self._can_edit(each.library) for each in candidates):
            raise Forbidden("You cannot change any of these copies")
        parts = {part.id: part for part in common_parts(candidates)}
        if not {*wanted.choices, *wanted.left} <= parts.keys():
            raise InvalidRequest("The copies have no such field")
        former_notes = self._notes.read(seen)

        choices = {parts[each]: number for each, number in wanted.choices.items() if each not in wanted.left}
        former: list[Former] = []
        problems: list[str] = []
        for number in dict.fromkeys(wanted.update):
            candidate = candidates[number]
            if not self._can_edit(candidate.library):
                continue
            change = updated(number, candidates, choices)
            if change is None:
                continue
            problem = self._save(candidate, change, candidates)
            if problem:
                problems.append(f"{self._libraries.name(candidate.library)}: {problem}")
            else:
                former.append(
                    Former(library=candidate.library, key=candidate.item.key, values=FormerValues.of(candidate.item))
                )
        present = self._read_again(candidates)
        self._notes.update([present])
        if former:
            agree(self._notes, choices, candidates, present)
        if wanted.left:
            places = [each.place for each in present]
            self._notes.leave({parts[each].name: places for each in wanted.left}, left=True)
        versions = {each.place: each.item.version for each in present}
        for each in former:
            each.version = versions.get(Place(each.library, each.key), 0)
        return UpdatedCopies(
            updated=len(former),
            problems=problems,
            former=former,
            notes=[
                FormerNotes(library=place.library, key=place.key, version=versions[place], notes=notes)
                for place, notes in former_notes.items()
                if place in versions and self._can_edit(place.library)
            ],
        )

    def _save(self, candidate: Candidate, change: ItemChange, candidates: Sequence[Candidate]) -> str:
        """Change a copy, and return the message if that fails."""
        content = self._libraries.open(candidate.library)
        try:
            for each in candidates:
                if each.library != candidate.library:
                    copy_names([each.item], self._libraries.open(each.library), content)
            [result] = content.save([change])
        except BibliographError as error:
            return error.message
        return "" if result.status is Status.SAVED else result.message or "The copy could not be changed"

    def _read_again(self, candidates: Sequence[Candidate]) -> list[Candidate]:
        found = []
        for each in candidates:
            items = self._libraries.open(each.library).get([each.item.key])
            found += [each._replace(item=item) for item in items]
        return found

    # Leaving differences, and undoing

    def compare_again(self, start: Place) -> list[Place]:
        """Forget that copies shall stay different, and return where they are.

        Raises:
            Forbidden: If the user can change none of the copies
        """
        candidates = self.compare(Finder(self._libraries).find(start)).candidates
        if not any(self._can_edit(each.library) for each in candidates):
            raise Forbidden("You cannot change any of these copies")
        places = [each.place for each in candidates]
        fields = {field for notes in self._notes.read(places).values() for field in notes.fields}
        self._notes.leave(dict.fromkeys(fields, places), left=False)
        return places

    def undo(self, former: FormerCopies) -> list[str]:
        """Restore copies, except those that somebody has changed since then.

        Returns:
            What to call the copies that stay as they are now
        """
        versions = {Place(each.library, each.key): each.version for each in former.notes}
        before = self._versions(versions)
        failed = restore_items(self._libraries, former.former)
        after = self._versions(versions)
        changed = {Place(each.library, each.key) for each in former.former}
        notes = {}
        for each in former.notes:
            place = Place(each.library, each.key)
            # A copy that could not be restored keeps its version, and what is noted about it is right
            is_restored = after.get(place) != before.get(place) if place in changed else True
            if before.get(place) == each.version and is_restored and place in after:
                notes[place] = each.notes.model_copy(update={"version": after[place]})
        self._notes.write(notes)
        return failed

    def _versions(self, places: Collection[Place]) -> dict[Place, int]:
        """The present versions of the items that the user can change."""
        found = {}
        for place in places:
            if place.library in self._libraries and self._can_edit(place.library):
                for item in self._libraries.open(place.library).get([place.key]):
                    found[place] = item.version
        return found


def comparison_of(candidates: list[Candidate], notes: Mapping[Place, ItemNotes]) -> Comparison:
    """What is different, with the best values."""
    names = [name_of(each.place) for each in candidates]
    decisions: list[Decision] = []
    left: list[Decision] = []
    for part in common_parts(candidates):
        cells = cells_of(part, candidates)
        known = {
            number: note
            for number in cells
            if (note := notes.get(candidates[number].place, ItemNotes()).fields.get(part.name))
        }
        decision = decide(part, cells, {number: note.seen for number, note in known.items()}, names)
        if decision:
            is_left = len(known) == len(cells) and all(note.left for note in known.values())
            (left if is_left else decisions).append(decision)
    return Comparison(candidates, decisions, left)


def agree(
    notes: Notes, choices: Mapping[ComparedPart, int], before: Sequence[Candidate], present: Sequence[Candidate]
) -> None:
    """Note that the chosen values are right.

    Args:
        notes: They contain the present values already
        choices: The number of the copy with the right value, by the field
        before: The copies before they were updated
        present: The same copies now
    """
    holders = {
        part.name: _holders(part, source, before, present) for part, source in choices.items() if part.name != TYPE_PART
    }
    notes.agree(holders, [each.place for each in present])


def _holders(part: ComparedPart, source: int, before: Sequence[Candidate], present: Sequence[Candidate]) -> list[Place]:
    """The copies that have the chosen value now."""
    cells = cells_of(part, before)
    if source not in cells:
        return []
    wanted = combined(cells, source)
    return [present[number].place for number, cell in cells_of(part, present).items() if cell.equals(wanted)]


def updated(number: int, candidates: Sequence[Candidate], choices: Mapping[ComparedPart, int]) -> ItemChange | None:
    """The change that gives a copy the chosen values, or None if it has them already.

    Args:
        number: The number of the copy
        candidates: All copies
        choices: The number of the copy with the right value, by the field
    """
    candidate = candidates[number]
    schema, item = candidate.schema, candidate.item
    change = ItemChange(key=item.key, version=item.version)
    item_type = item.type
    for part, source in choices.items():
        if part.name == TYPE_PART and candidates[source].item.type in schema.types:
            item_type = candidates[source].item.type
    creators = [Creator(**each.model_dump(exclude={"name"})) for each in item.creators]
    if item_type != item.type:
        _change_type(change, candidate, item_type)
        creators = change.creators or []
    info = schema.types.get(item_type)
    for part, source in choices.items():
        cells = cells_of(part, candidates)
        if part.name == TYPE_PART or source not in cells:
            continue
        wanted = combined(cells, source)
        if number in cells and cells[number].equals(wanted):
            continue
        if part.name == CREATORS_PART:
            if info is None or info.creators:
                roles = info.creators if info else []
                change.creators = creators_of(wanted, roles, candidates[source].item.creators, creators)
                if not schema.identifiers:
                    change.creators = [each.model_copy(update={"pids": []}) for each in change.creators]
            continue
        name = schema.field_for(item_type, part.name)
        if name is None:
            continue
        change.fields[name] = wanted.names[0].family if wanted.names else ""
        if schema.identifiers and schema.fields[name].names:
            change.pids[name] = list(wanted.names[0].pids) if wanted.names else []
    is_same = item_type == item.type and not change.fields and change.creators is None
    return None if is_same else change


def _change_type(change: ItemChange, candidate: Candidate, item_type: str) -> None:
    """Let the values of an item move to the fields of another type. What it has no field for is kept in `extra`."""
    schema, item = candidate.schema, candidate.item
    info = schema.types[item_type]
    change.type = item_type
    change.fields = dict.fromkeys(item.fields, "")
    change.pids = {name: [] for name in item.pids}
    rest = []
    for base, name in candidate.fields().items():
        target = schema.field_for(item_type, base)
        if target is None:
            rest.append(f"{name}: {item.fields[name]}")
            continue
        change.fields[target] = item.fields[name]
        if item.pids.get(name) and schema.fields[target].names:
            change.pids[target] = item.pids[name]
    if rest and "extra" in info.fields:
        change.fields["extra"] = "\n".join([*filter(None, [item.fields.get("extra")]), *rest])
    change.creators = [
        Creator(
            role=each.role if each.role in info.creators else info.creators[0],
            family=each.family,
            given=each.given,
            pids=each.pids,
        )
        for each in item.creators
        if info.creators
    ]


def _name(part: ComparedPart, candidates: Sequence[Candidate]) -> FieldName:
    return FieldName(
        name=part.name, labels={} if part.name in (TYPE_PART, CREATORS_PART) else labels_of(part, candidates)
    )


def _row(decision: Decision, candidates: Sequence[Candidate]) -> CopyRow:
    part, cells = decision.part, decision.cells
    wanted: dict[int, Cell] = {number: combined(cells, number) for number in cells}
    numbers = sorted(cells)
    name = _name(part, candidates)
    values = []
    for number, each in enumerate(candidates):
        if number not in cells:
            values.append(CopyValue(exists=False, can_choose=False, same_as=number))
            continue
        same = next(other for other in numbers if wanted[other] == wanted[number] or other == number)
        values.append(CopyValue(**{**shown_value(part, each).model_dump(), "same_as": same}))
    return CopyRow(
        id=part.id,
        name=name.name,
        labels=name.labels,
        values=values,
        changes=[
            [other for other in numbers if not cells[other].equals(wanted[number])] if number in cells else []
            for number in range(len(candidates))
        ],
        suggested=decision.suggested,
        reason=decision.reason,
        newer=decision.newer,
    )
