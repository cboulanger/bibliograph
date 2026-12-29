"""Updates the copies of many items at once, where it is clear which value is right."""

from collections.abc import Callable, Collection, Iterable, Sequence
from itertools import batched

from bibliograph.plugin_api import (
    BibliographError,
    ComparedPart,
    ItemChange,
    Place,
    Status,
    UserLibraries,
    copy_names,
)
from pydantic import BaseModel

from .deciding import Decision, Reason
from .notes import Notes
from .overview import Copies, Overview, read_candidates
from .updating import Comparison, agree, updated

UPDATED_AT_ONCE = 50
LISTED_PROBLEMS = 20


class ItemDifferences(BaseModel):
    """How the copies of an item differ."""

    clear: list[str]
    """The libraries that change if linked, newer and missing values are taken over"""
    complete: list[str]
    """Those that change if more complete values are taken over"""
    is_open: bool
    """Whether there are differences that a user has to look at"""


class ConcernedLibrary(BaseModel):
    """A library with copies that differ."""

    id: str
    name: str
    can_edit: bool


class Differences(BaseModel):
    """What the user has to know before updating many items."""

    items: list[ItemDifferences]
    """Only those whose copies differ"""
    libraries: list[ConcernedLibrary]


class UpdatedItems(BaseModel):
    """The result."""

    items: int
    """How many items have got other values, in at least one library"""
    problems: list[str]
    """A long list is cut off"""
    more_problems: int


class ManyItems:
    """Compares and updates the copies of many items."""

    def __init__(self, libraries: UserLibraries, notes: Notes, overview: Overview):
        self._libraries = libraries
        self._notes = notes
        self._overview = overview

    def summarize(self, library: str, keys: Collection[str]) -> Differences:
        """How the copies of items in a library differ."""
        items = []
        concerned: set[str] = set()
        for batch in batched(self._groups(library, keys), UPDATED_AT_ONCE, strict=False):
            for comparison in self._overview.compare(self._libraries, batch).values():
                if not comparison.decisions:
                    continue
                clear = [each for each in comparison.decisions if each.is_clear]
                complete = [each for each in comparison.decisions if each.reason is Reason.COMPLETE]
                items.append(
                    ItemDifferences(
                        clear=_changed(comparison, clear),
                        complete=_changed(comparison, complete),
                        is_open=len(clear) + len(complete) < len(comparison.decisions),
                    )
                )
                concerned |= set(_changed(comparison, comparison.decisions))
        return Differences(
            items=items,
            libraries=[
                ConcernedLibrary(id=each, name=self._libraries.name(each), can_edit=self._can_edit(each))
                for each in sorted(concerned, key=lambda each: (each != library, self._libraries.name(each)))
            ],
        )

    def update(
        self,
        library: str,
        keys: Collection[str],
        targets: Collection[str],
        *,
        clear: bool,
        complete: bool,
        report: Callable[[int, int], None],
    ) -> UpdatedItems:
        """Let copies have the best values.

        Args:
            library: ID of the library with the items
            keys: The items
            targets: The libraries to change. Those that the user cannot change stay as they are
            clear: Whether to take over linked, newer and missing values
            complete: Whether to take over more complete values
            report: Receives how many items are done, and of how many
        """
        problems: list[str] = []
        editable = set()
        for target in targets:
            if target not in self._libraries or not self._can_edit(target):
                continue
            try:
                self._libraries.open(target).refresh()
                editable.add(target)
            except BibliographError as error:
                problems.append(f"{self._libraries.name(target)}: {error.message}")
        groups = self._groups(library, keys)
        count = 0
        for number, batch in enumerate(batched(groups, UPDATED_AT_ONCE, strict=False)):
            report(number * UPDATED_AT_ONCE, len(groups))
            comparisons = list(self._overview.compare(self._libraries, batch).values())
            wanted = [
                {
                    each.part: each.suggested
                    for each in comparison.decisions
                    if each.suggested is not None
                    and ((clear and each.is_clear) or (complete and each.reason is Reason.COMPLETE))
                }
                for comparison in comparisons
            ]
            changed = self._save(comparisons, wanted, editable, problems)
            self._note(comparisons, wanted, changed)
            count += sum(any(each.place in changed for each in comparison.candidates) for comparison in comparisons)
        return UpdatedItems(
            items=count, problems=problems[:LISTED_PROBLEMS], more_problems=max(0, len(problems) - LISTED_PROBLEMS)
        )

    def _groups(self, library: str, keys: Collection[str]) -> list[Copies]:
        wanted = {Place(library, key) for key in keys}
        return [group for group in self._overview.find(self._libraries, library) if not wanted.isdisjoint(group)]

    def _can_edit(self, library: str) -> bool:
        try:
            return self._libraries.can_edit(library)
        except BibliographError:
            return False

    def _save(
        self,
        comparisons: Sequence[Comparison],
        wanted: Sequence[dict[ComparedPart, int]],
        editable: Collection[str],
        problems: list[str],
    ) -> set[Place]:
        """Change the copies, and return which of them have changed."""
        changes: dict[str, list[ItemChange]] = {}
        sources: dict[str, dict[Place, None]] = {}
        items = {each.place: each.item for comparison in comparisons for each in comparison.candidates}
        for comparison, choices in zip(comparisons, wanted, strict=True):
            for number, candidate in enumerate(comparison.candidates):
                change = updated(number, comparison.candidates, choices) if candidate.library in editable else None
                if change:
                    changes.setdefault(candidate.library, []).append(change)
                    others = (each.place for each in comparison.candidates if each.library != candidate.library)
                    sources.setdefault(candidate.library, {}).update(dict.fromkeys(others))
        saved: set[Place] = set()
        for library, own in changes.items():
            try:
                content = self._libraries.open(library)
                for source in {place.library for place in sources[library]}:
                    used = [items[place] for place in sources[library] if place.library == source]
                    copy_names(used, self._libraries.open(source), content)
                results = content.save(own)
            except BibliographError as error:
                problems.append(f"{self._libraries.name(library)}: {error.message}")
                continue
            for result in results:
                place = Place(library, result.key)
                if result.status is Status.SAVED:
                    saved.add(place)
                else:
                    label = self._libraries.describe(library, items[place]).label or result.key
                    reason = result.message or "Somebody else has changed it in the meantime"
                    problems.append(f"{self._libraries.name(library)}, {label}: {reason}")
        return saved

    def _note(
        self, comparisons: Sequence[Comparison], wanted: Sequence[dict[ComparedPart, int]], changed: Collection[Place]
    ) -> None:
        """Note which values are right now."""
        concerned = [
            (comparison, choices)
            for comparison, choices in zip(comparisons, wanted, strict=True)
            if any(each.place in changed for each in comparison.candidates)
        ]
        places = [each.place for comparison, _ in concerned for each in comparison.candidates]
        found = read_candidates(self._libraries, places)
        complete = [
            (comparison, choices)
            for comparison, choices in concerned
            if all(each.place in found for each in comparison.candidates)
        ]
        self._notes.update([[found[each.place] for each in comparison.candidates] for comparison, _ in complete])
        for comparison, choices in complete:
            present = [found[each.place] for each in comparison.candidates]
            agree(self._notes, choices, comparison.candidates, present)


def _changed(comparison: Comparison, decisions: Iterable[Decision]) -> list[str]:
    """The libraries in which copies are outdated."""
    numbers = {number for decision in decisions for number in decision.outdated()}
    return sorted({comparison.candidates[number].library for number in numbers})
