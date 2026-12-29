"""Merges items that describe the same publication.

Within a library, one item remains, and the others go to the trash. Across libraries, each library keeps its item, and all that
remain are related to each other. Several libraries cannot be changed in one transaction, so the order matters: whatever fails,
nothing is lost, and merging again completes it.
"""

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence

from bibliograph.plugin_api import (
    NO_PUBLICATIONS,
    BibliographError,
    Conflict,
    Creator,
    InvalidRequest,
    Item,
    ItemChange,
    LibraryContent,
    NotFound,
    ObjectKind,
    Qualifier,
    ServiceUnavailable,
    Statement,
    Status,
    WriteResult,
    copy_names,
    file_version,
)
from pydantic import BaseModel, Field

from .comparing import Candidate, Row, merged_content, rows_of
from .libraries import DIFFERENT_FROM, REPLACES, SAME_AS, Libraries, Place, related, relation

ATTEMPTS = 3
"""How often to try again if somebody changes an item at the same moment"""
FILE_NAME = "filename"


class ComparedItem(BaseModel):
    """An item in the comparison."""

    library: str
    library_name: str
    key: str
    version: int
    label: str
    type: str
    folders: list[str]
    tags: list[str]
    notes: int
    attachments: int
    can_edit: bool
    can_relate: bool


class Comparison(BaseModel):
    """What the user has to know before merging."""

    items: list[ComparedItem]
    rows: list[Row]
    types: dict[str, list[str]]
    """The types of these items that each library has"""


class ChosenItem(BaseModel):
    """An item as the user has seen it."""

    library: str
    key: str
    version: int


class Wanted(BaseModel):
    """How to merge."""

    items: list[ChosenItem]
    """All items in the order of the comparison"""
    kept: dict[str, str] = {}
    """Keys of the items that remain, by library. Otherwise, it is the first one"""
    takes_over: list[str] = []
    """Other libraries whose items get the chosen values too"""
    choices: dict[str, int] = {}
    """The number of the item whose value is wanted, by the ID of the row"""


class FormerValues(BaseModel):
    """What users can choose, and what comes together from several items."""

    type: str
    fields: dict[str, str]
    pids: dict[str, list[str]]
    creators: list[Creator]
    tags: list[str]
    folders: list[str]


class Former(BaseModel):
    """What an item was like before. What is null was not changed."""

    library: str
    key: str
    version: int = 0
    """After merging. If it is another one now, somebody has changed the item since then"""
    values: FormerValues | None = None
    parent: str | None = None
    statements: list[Statement] | None = Field(default=None, max_length=1000)
    was_merged: bool = False
    """Whether the item went to the trash"""


class MergedLibrary(BaseModel):
    """What has happened in a library."""

    name: str
    trashed: int = 0
    problem: str = ""


class Merged(BaseModel):
    """The result."""

    libraries: list[MergedLibrary]
    """Those that the user can change"""
    related: int
    """How many items in different libraries are related to each other now"""
    former: list[Former]
    """What is needed to undo it, in the order of the changes"""


class Merger:
    """Compares and merges items in the libraries of a user."""

    def __init__(self, libraries: Libraries, own: Collection[str]):
        """
        Args:
            libraries: What the user can open
            own: The libraries that belong to no other system
        """
        self._libraries = libraries
        self._own = own
        self._former: dict[Place, Former] = {}

    def compare(self, places: Sequence[Place]) -> Comparison:
        """The items, and in which parts they differ.

        Raises:
            NotFound: If an item does not exist
            InvalidRequest: If an item cannot be merged
        """
        candidates = self._read(places)
        return Comparison(
            items=[self._compared(each) for each in candidates],
            rows=rows_of(candidates),
            types={
                each.library: sorted({other.item.type for other in candidates} & each.schema.types.keys())
                for each in candidates
            },
        )

    def _read(self, places: Sequence[Place]) -> list[Candidate]:
        if len(set(places)) < max(2, len(places)):
            raise InvalidRequest("Merging needs several different items")
        candidates = [
            Candidate(each, self._libraries.read(each), self._libraries.open(each.library).schema) for each in places
        ]
        for _, item, _ in candidates:
            if item.trashed:
                raise NotFound("An item is in the trash")
            if item.parent or item.type in NO_PUBLICATIONS:
                raise InvalidRequest("Notes and attachments cannot be merged")
        return candidates

    def _compared(self, candidate: Candidate) -> ComparedItem:
        place, item, _ = candidate
        children = self._libraries.open(place.library).children([place.key])
        notes = sum(each.type == "note" for each in children)
        target = self._libraries.describe(place.library, item)
        return ComparedItem(
            library=place.library,
            library_name=target.library_name,
            key=place.key,
            version=item.version,
            label=target.label,
            type=item.type,
            folders=item.folders,
            tags=item.tags,
            notes=notes,
            attachments=len(children) - notes,
            can_edit=self._libraries.can_edit(place.library),
            can_relate=self._libraries.can_relate(place.library),
        )

    def merge(self, wanted: Wanted) -> Merged:
        """Merge items.

        Raises:
            Conflict: If somebody has changed one of them since the user has seen it. Then nothing is changed
            NotFound: If an item does not exist
            InvalidRequest: If an item cannot be merged
        """
        places = [Place(each.library, each.key) for each in wanted.items]
        editable = [each for each in dict.fromkeys(place.library for place in places) if self._libraries.can_edit(each)]
        problems: dict[str, str] = {}
        for library in editable:
            try:
                self._libraries.open(library).refresh()
            except BibliographError as error:
                problems[library] = error.message
        candidates = self._read(places)
        if any(each.item.version != seen.version for each, seen in zip(candidates, wanted.items, strict=True)):
            raise Conflict("Somebody else has changed one of the items in the meantime")
        if any(not 0 <= number < len(candidates) for number in wanted.choices.values()):
            raise InvalidRequest("There is no such item")

        kept = {library: _kept(library, candidates, wanted.kept.get(library)) for library in editable}
        moved = {
            each.place: kept[each.library].place
            for each in candidates
            if each.library in kept and each != kept[each.library]
        }
        remaining = [each.place for each in candidates if each.place not in moved]
        takes_over = {places[0].library, *wanted.takes_over}
        for library in editable:
            if library not in problems:
                problems |= self._try(
                    library,
                    lambda library=library: self._merge_into(  # type: ignore[misc]
                        kept[library], candidates, moved, remaining, wanted.choices, takes_over=library in takes_over
                    ),
                )
        done = {place: target for place, target in moved.items() if place.library not in problems}
        related_items = {
            place
            for each in candidates
            if each.place in done
            for statement in each.item.statements
            if (place := _place(statement, each.library))
        }
        self._redirect(done, set(places), related_items)
        trashed: dict[str, int] = {}
        for library in editable:
            merged = [each for each in candidates if each.library == library and each.place in done]
            if merged:
                failed = self._try(library, lambda library=library, merged=merged: self._trash(library, merged))  # type: ignore[misc]
                problems |= failed
                trashed[library] = 0 if failed else len(merged)
        return Merged(
            libraries=[
                MergedLibrary(
                    name=self._libraries.name(each), trashed=trashed.get(each, 0), problem=problems.get(each, "")
                )
                for each in editable
            ],
            related=len(remaining) if len({each.library for each in remaining}) > 1 else 0,
            former=self._former_states(),
        )

    @staticmethod
    def _try(library: str, action: Callable[[], None]) -> dict[str, str]:
        try:
            action()
        except BibliographError as error:
            return {library: error.message}
        return {}

    def _merge_into(
        self,
        kept: Candidate,
        candidates: Sequence[Candidate],
        moved: Mapping[Place, Place],
        remaining: Sequence[Place],
        choices: Mapping[str, int],
        *,
        takes_over: bool,
    ) -> None:
        """Change the item that remains in a library, and move the notes and attachments of the others to it."""
        library, item = kept.library, kept.item
        content = self._libraries.open(library)
        others = [each for each in candidates if moved.get(each.place) == kept.place]
        change = ItemChange(key=item.key, version=item.version)
        former = self._note(kept.place)
        if takes_over or others:
            change = merged_content(kept, others, candidates, choices, takes_over=takes_over)
            former.values = FormerValues(
                type=item.type,
                fields=item.fields,
                pids=item.pids,
                creators=[Creator(**each.model_dump(exclude={"name"})) for each in item.creators],
                tags=item.tags,
                folders=item.folders,
            )
        if takes_over:
            for each in candidates:
                if each.library != library:
                    copy_names([each.item], self._libraries.open(each.library), content)
        lost: list[Statement] = []
        if self._libraries.can_relate(library):
            former.statements = item.statements
            change.statements = _merged_statements(kept, others, moved, remaining)
            lost = [each for each in item.statements if each not in change.statements]
        [result] = content.save([change])
        if result.status in (Status.INVALID, Status.REFUSED) and change.statements is not None and lost:
            # Zotero does not let us remove what it has noted itself
            change.statements = [*change.statements, *(each for each in lost if each.predicate == SAME_AS)]
            [result] = content.save([change])
        _check([result])
        self._move_children(content, kept.place, [each.place.key for each in others])

    def _move_children(self, content: LibraryContent, kept: Place, others: Sequence[str]) -> None:
        if not others:
            return
        children = content.children(others)
        if kept.library in self._own:
            children = _without_same_files(content, content.children([kept.key]), children)
        for each in children:
            self._note(Place(kept.library, each.key)).parent = each.parent
        _check(
            _change(
                content,
                [each.key for each in children],
                lambda item: ItemChange(key=item.key, version=item.version, parent=kept.key),
            )
        )

    def _redirect(
        self, moved: Mapping[Place, Place], group: Collection[Place], related_items: Collection[Place]
    ) -> None:
        """Let the relations of all other items lead to the items that remain.

        If this fails somewhere, the relation leads to an item in the trash, and the one that remains tells that it replaces it.

        Args:
            moved: The items that remain, by those that were merged into them
            group: All items of the merger
            related_items: Those to which the merged ones are related. Often, the relation is noted at both ends, and there are
                libraries that cannot search for relations
        """
        for library in self._libraries if moved else ():
            objects = [
                name
                for place in moved
                for name in ({place.key} if place.library == library else set()) | {f"{place.library}/{place.key}"}
            ]
            try:
                if self._libraries.can_relate(library):
                    others = [each.key for each in related_items if each.library == library]
                    self._redirect_in(library, objects, others, moved, group)
            except BibliographError:
                continue

    def _redirect_in(
        self,
        library: str,
        objects: Sequence[str],
        others: Sequence[str],
        moved: Mapping[Place, Place],
        group: Collection[Place],
    ) -> None:
        content = self._libraries.open(library)
        found = {each.key: each for each in [*content.referring(objects), *(content.get(others) if others else [])]}

        def redirected(item: Item) -> list[Statement]:
            place = Place(library, item.key)
            return _distinct(
                [
                    new
                    for each in item.statements
                    if (new := _redirected(each, library, moved)) is not None and not _is_about_itself(new, place)
                ]
            )

        def change(item: Item) -> ItemChange:
            return ItemChange(key=item.key, version=item.version, statements=redirected(item))

        def add(item: Item) -> ItemChange:
            both = [*item.statements, *(each for each in redirected(item) if each not in item.statements)]
            return ItemChange(key=item.key, version=item.version, statements=both)

        items = [
            each
            for each in found.values()
            if Place(library, each.key) not in group and redirected(each) != each.statements
        ]
        for each in items:
            self._note(Place(library, each.key)).statements = each.statements
        refused = [each.key for each in _change(content, [each.key for each in items], change)]
        # Zotero does not let us remove what it has noted itself
        _change(content, refused, add)

    def _trash(self, library: str, merged: Sequence[Candidate]) -> None:
        for each in merged:
            former = self._note(each.place)
            former.was_merged = True
            if self._libraries.can_relate(library):
                # Relations that Zotero keeps at both ends have changed too
                former.statements = each.item.statements
        _check(
            _change(
                self._libraries.open(library),
                [each.place.key for each in merged],
                lambda item: ItemChange(key=item.key, version=item.version, trashed=True),
            )
        )

    def _note(self, place: Place) -> Former:
        """What to remember about an item that is going to change."""
        return self._former.setdefault(place, Former(library=place.library, key=place.key))

    def _former_states(self) -> list[Former]:
        """All that was noted, with the present versions."""
        keys: dict[str, list[str]] = {}
        for place in self._former:
            keys.setdefault(place.library, []).append(place.key)
        for library, own in keys.items():
            for item in self._libraries.open(library).get(own):
                self._former[Place(library, item.key)].version = item.version
        return [each for each in self._former.values() if each.version]


def _kept(library: str, candidates: Sequence[Candidate], key: str | None) -> Candidate:
    own = [each for each in candidates if each.library == library]
    found = next((each for each in own if key in (None, each.place.key)), None)
    if found is None:
        raise InvalidRequest("The item to keep is not one of these")
    return found


def _check(results: Iterable[WriteResult[Item]]) -> None:
    failed = next((each for each in results if each.status is not Status.SAVED), None)
    if failed:
        raise ServiceUnavailable(failed.message or "An item could not be changed")


def _change(
    content: LibraryContent, keys: Sequence[str], build: Callable[[Item], ItemChange]
) -> list[WriteResult[Item]]:
    """Change items, again if somebody else changes them at the same moment, and return what has failed."""
    failed: list[WriteResult[Item]] = []
    left = list(keys)
    for _ in range(ATTEMPTS):
        changes = [build(item) for item in content.get(left)] if left else []
        results = content.save(changes) if changes else []
        conflicts = [each for each in results if each.status is Status.CONFLICT]
        failed += [each for each in results if each.status not in (Status.SAVED, Status.CONFLICT)]
        left = [each.key for each in conflicts]
        if not left:
            return failed
    return [*failed, *conflicts]


def _without_same_files(content: LibraryContent, present: Iterable[Item], added: Iterable[Item]) -> list[Item]:
    """Leave out attachments with the same file as another one. They stay with the item in the trash."""

    def version(item: Item) -> str | None:
        if not item.fields.get(FILE_NAME):
            return None
        try:
            with content.open_file(item.key) as file:
                return file_version(file.path)
        except BibliographError:
            return None

    known = {version(each) for each in present}
    result = []
    for each in added:
        own = version(each)
        if own is None or own not in known:
            result.append(each)
            known.add(own)
    return result


# Relations


def _merged_statements(
    kept: Candidate, others: Sequence[Candidate], moved: Mapping[Place, Place], remaining: Sequence[Place]
) -> list[Statement]:
    """The relations of all items of a library, and those that tell about the merger."""
    place = kept.place
    group = {*moved, *remaining}
    result = []
    for candidate in [kept, *others]:
        for each in candidate.item.statements:
            if each.predicate == DIFFERENT_FROM and _place(each, place.library) in group and not each.subject:
                continue  # The user has decided otherwise
            new = _redirected(each, place.library, moved)
            if _is_about_itself(new, place):
                continue
            # Another item cannot have a statement with the same ID
            result.append(new if candidate == kept else new.model_copy(update={"id": ""}))
    same = related(result, place.library, SAME_AS)
    replaced = related(result, place.library, REPLACES)
    result += [
        relation(SAME_AS, each, place.library)
        for each in remaining
        if each.library != place.library and each not in same
    ]
    result += [relation(REPLACES, each.place, place.library) for each in others if each.place not in replaced]
    return _distinct(result)


def _place(entry: Qualifier, library: str) -> Place | None:
    return Place.of(entry.object, library) if entry.kind is ObjectKind.ITEM else None


def _is_about_itself(statement: Statement, place: Place) -> bool:
    return not statement.subject and _place(statement, place.library) == place


def _redirected(statement: Statement, library: str, moved: Mapping[Place, Place]) -> Statement:
    """The statement with the items that remain, instead of those that were merged into them."""

    def update(entry: Qualifier) -> dict[str, str]:
        place = _place(entry, library)
        # What was replaced is just the item in the trash
        if place is None or place not in moved or entry.predicate == REPLACES:
            return {}
        return {"object": moved[place].seen_from(library)}

    qualifiers = [each.model_copy(update=update(each)) for each in statement.qualifiers]
    return statement.model_copy(update={**update(statement), "qualifiers": qualifiers})


def _distinct(statements: Iterable[Statement]) -> list[Statement]:
    """The statements without those that say the same."""
    return list({each.model_dump_json(exclude={"id"}): each for each in reversed(list(statements))}.values())[::-1]


# Undo


def separate(libraries: Libraries, former: Sequence[Former]) -> list[str]:
    """Undo a merger, except for items that somebody has changed since then.

    Returns:
        What to call the items that stay as they are now
    """
    failed: list[str] = []
    ready: list[Former] = []
    for each in former:
        place = Place(each.library, each.key)
        try:
            item = libraries.read(place)
            can_change = libraries.can_edit(each.library)
        except BibliographError:
            failed.append(each.key)
            continue
        if can_change and item.version == each.version:
            ready.append(each)
        else:
            failed.append(_label(libraries, each.library, item))
    # The items come back first, because their notes belong to them
    for each in reversed(ready):
        content = libraries.open(each.library)
        problems = _change(content, [each.key], lambda item, each=each: _restored(item, each))  # type: ignore[misc]
        if problems:
            failed.append(_label(libraries, each.library, libraries.read(Place(each.library, each.key))))
    return list(dict.fromkeys(failed))


def _restored(item: Item, former: Former) -> ItemChange:
    change = ItemChange(key=item.key, version=item.version, statements=former.statements)
    if former.was_merged:
        change.trashed = False
    if former.parent:
        change.parent = former.parent
    if former.values:
        values = former.values
        change.type = values.type
        change.fields = dict.fromkeys(item.fields, "") | values.fields
        empty: dict[str, list[str]] = {name: [] for name in item.pids}
        change.pids = empty | values.pids
        change.creators, change.tags, change.folders = values.creators, values.tags, values.folders
    return change


def _label(libraries: Libraries, library: str, item: Item) -> str:
    return libraries.describe(library, item).label or item.fields.get("title") or item.key
