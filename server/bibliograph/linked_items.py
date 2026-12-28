"""Items at the other end of statements, as far as a user can see them.

Several plugins show what an item is connected with, in this library and in others.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from enum import StrEnum

from pydantic import BaseModel

from bibliograph.access import LibraryAccess, User
from bibliograph.errors import BibliographError
from bibliograph.library_api import Item, ItemRow, LibraryContent, LibraryStore, ObjectKind, Schema, Statement

SHOWN_CREATORS = 3
_YEAR = re.compile(r"[0-9]{4}")


class TargetState(StrEnum):
    """What the user can see of an item."""

    KNOWN = "known"
    TRASHED = "trashed"
    MISSING = "missing"
    """It was deleted"""
    HIDDEN = "hidden"
    """It is in a library that the user cannot open, or that does not exist"""


class Target(BaseModel):
    """An item at the other end of a statement."""

    state: TargetState
    library: str = ""
    library_name: str = ""
    """Empty if it is the library of the item in question"""
    key: str = ""
    creators: str = ""
    """In one line"""
    year: str = ""
    title: str = ""
    label: str = ""
    """Persons, year and title. It can be empty"""


class Incoming(BaseModel):
    """A statement of another item that has the item in question as its object."""

    source: Target
    """The other item"""
    statement: Statement


class LinkedItems:
    """Finds what the statements of the items in a library lead to, and what leads to these items."""

    def __init__(self, store: LibraryStore, libraries: Iterable[LibraryAccess], user: User, library: str):
        """
        Args:
            store: The content of all libraries
            libraries: Those that the user can open
            user: Nothing is found that this user cannot see
            library: The one with the items in question. The caller has checked the right to it
        """
        self._store = store
        self._libraries = {access.id: access for access in libraries}
        self._user = user
        self._library = library
        self.content = store.open(library, user)

    def targets(self, objects: Iterable[str]) -> dict[str, Target]:
        """The items that these objects of statements stand for, by the object."""
        by_library: dict[str, dict[str, str]] = {}
        for each in objects:
            own, _, key = each.rpartition("/")
            by_library.setdefault(own or self._library, {})[key] = each
        found: dict[str, Target] = {}
        for library, keys in by_library.items():
            found |= self._targets(library, keys)
        return found

    def incoming(self, key: str) -> list[Incoming]:
        """The statements in all libraries that lead to an item. Those of items in the trash are left out."""
        found: list[Incoming] = []
        for access in self._libraries.values():
            try:
                content = self.content if access.id == self._library else self._store.open(access.id, self._user)
                found += self._incoming(key, access.id, content)
            except BibliographError:
                continue  # Another system does not answer. This must not hide what the others have
        return found

    def row(self, row: ItemRow) -> Target:
        """An item of the library that a search has found."""
        return _target(self._library, "", row.key, row.creators, row.year, row.title)

    def item(self, item: Item) -> Target:
        """An item of the library."""
        return self._describe(self._library, item, self.content.schema)

    def _incoming(self, key: str, library: str, content: LibraryContent) -> Iterable[Incoming]:
        objects = {f"{self._library}/{key}"} | ({key} if library == self._library else set())
        for item in content.referring(list(objects)):
            for statement in item.statements:
                if statement.kind is ObjectKind.ITEM and statement.object in objects:
                    yield Incoming(source=self._describe(library, item, content.schema), statement=statement)

    def _targets(self, library: str, keys: Mapping[str, str]) -> dict[str, Target]:
        """Items of one library, by the object that stands for them.

        Args:
            library: ID of the library
            keys: The objects, by the keys of the items
        """
        content: LibraryContent | None = self.content
        if library != self._library:
            try:
                content = self._store.open(library, self._user) if library in self._libraries else None
            except BibliographError:
                content = None
        if content is None:
            return {each: Target(state=TargetState.HIDDEN) for each in keys.values()}
        found = {item.key: self._describe(library, item, content.schema) for item in content.get(list(keys))}
        name = self._name(library)
        return {
            each: found.get(key) or Target(state=TargetState.MISSING, library=library, library_name=name, key=key)
            for key, each in keys.items()
        }

    def _describe(self, library: str, item: Item, schema: Schema) -> Target:
        def value(base: str) -> str:
            return item.fields.get(schema.field_for(item.type, base) or "", "")

        names = [creator.name for creator in item.creators if creator.role == item.creators[0].role]
        creators = short_list(names, "; ")
        year = _YEAR.search(value("date"))
        target = _target(library, self._name(library), item.key, creators, year.group() if year else "", value("title"))
        return target.model_copy(update={"state": TargetState.TRASHED}) if item.trashed else target

    def _name(self, library: str) -> str:
        if library == self._library or library not in self._libraries:
            return ""
        return self._libraries[library].name


def _target(library: str, name: str, key: str, creators: str, year: str, title: str) -> Target:
    return Target(
        state=TargetState.KNOWN,
        library=library,
        library_name=name,
        key=key,
        creators=creators,
        year=year,
        title=title,
        label=one_line(creators, year, title),
    )


def short_list(names: Sequence[str], separator: str) -> str:
    """The first names, and whether there are more."""
    return separator.join(names[:SHOWN_CREATORS]) + (" et al." if len(names) > SHOWN_CREATORS else "")


def one_line(creators: str, year: str, title: str) -> str:
    """A publication in one line, for example `Smith, Jane (1990): Title`. Each part can be empty."""
    start = " ".join(part for part in (creators, f"({year})" if year else "") if part)
    return ": ".join(part for part in (start, title) if part)


def describe(item: Item, schema: Schema) -> tuple[str, str, str]:
    """Persons in one line, year and title of an item, with the names as printed. Each can be empty."""

    def value(base: str) -> str:
        return item.fields.get(schema.field_for(item.type, base) or "", "")

    names = [creator.family for creator in item.creators if creator.role == item.creators[0].role]
    year = _YEAR.search(value("date"))
    return short_list(names, ", "), year.group() if year else "", value("title")


def label_of(item: Item, schema: Schema) -> str:
    """An item in one line, for example `Smith (1990): Title`."""
    return one_line(*describe(item, schema))
