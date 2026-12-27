"""What the page "Relations" of the editor needs: vocabularies, and what is at the other end of a relation.

The statements themselves are part of the items, see `Statement` in the plugin API.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from enum import StrEnum
from typing import Annotated

from bibliograph.plugin_api import (
    Authorities,
    BibliographError,
    CurrentUser,
    Item,
    ItemQuery,
    LibraryAccess,
    LibraryContent,
    LibraryStore,
    NotFound,
    ObjectKind,
    Permission,
    Schema,
    SortKey,
    Statement,
    Vocabularies,
    Vocabulary,
    get,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from fastapi import Query
from pydantic import BaseModel

from .vocabularies import RELATED, VOCABULARIES

FOUND = 20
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
    """An item at the other end of a relation."""

    state: TargetState
    library: str = ""
    library_name: str = ""
    """Empty if it is the library of the item in question"""
    key: str = ""
    label: str = ""
    """Persons, year and title. It can be empty"""


class Incoming(BaseModel):
    """A statement of another item that has the item in question as its object."""

    source: Target
    """The other item"""
    statement: Statement


class Links(BaseModel):
    """What the statements of an item point to, and what points to it."""

    items: dict[str, Target]
    """By the object of the statement"""
    names: dict[str, str]
    """What authority files and the library know about IRIs"""
    incoming: list[Incoming]


class Plugin(BasePlugin, Vocabularies):
    """The server side of the plugin."""

    @provides(Vocabularies)
    def own_vocabularies(self) -> Vocabularies:
        """Other plugins can use the predicates too."""
        return self

    def vocabularies(self) -> Sequence[Vocabulary]:
        """Those that every installation offers."""
        return VOCABULARIES

    @get("/vocabularies")
    def list_vocabularies(self) -> list[Vocabulary]:
        """The predicates that are offered."""
        services = [plugin for plugin in self.context.services(Vocabularies) if plugin is not self]
        others = [each for plugin in services for each in plugin.vocabularies()]
        offered: set[str] = set()
        result = []
        for vocabulary in [*VOCABULARIES, *others]:
            terms = [term for term in vocabulary.terms if term.iri not in offered]
            offered.update(term.iri for term in terms)
            result.append(vocabulary.model_copy(update={"terms": terms}))
        return result

    @get("/libraries/{library}/items/{key}/links", Permission.VIEW)
    def describe_links(self, library: str, key: str, user: CurrentUser) -> Links:
        """What is at the other end of the relations of an item."""
        store = self.context.service(LibraryStore)
        content = store.open(library, user)
        items = content.get([key])
        if not items:
            raise NotFound("This item does not exist any more")
        # Those of qualifiers too, and IRIs that are subjects
        entries = [entry for each in items[0].statements for entry in (each, *each.qualifiers)]
        libraries = {access.id: access for access in self.context.access.libraries(user)}
        incoming: list[Incoming] = []
        for access in libraries.values():
            try:
                other = content if access.id == library else store.open(access.id, user)
                incoming += _incoming(library, key, access, other)
            except BibliographError:
                continue  # Another system does not answer. This must not hide the other relations
        # Zotero notes at both ends that two items are related. That is one relation
        mutual = {
            (each.object if "/" in each.object else f"{library}/{each.object}")
            for each in items[0].statements
            if is_mutual(each)
        }
        incoming = [
            each
            for each in incoming
            if not (is_mutual(each.statement) and f"{each.source.library}/{each.source.key}" in mutual)
        ]
        iris = {entry.object for entry in entries if entry.kind is ObjectKind.IRI}
        iris |= {
            each.subject for each in [*items[0].statements, *(each.statement for each in incoming)] if each.subject
        }
        objects = {entry.object for entry in entries if entry.kind is ObjectKind.ITEM}

        def opened(library_id: str) -> LibraryContent | None:
            if library_id == library:
                return content
            try:
                return store.open(library_id, user) if library_id in libraries else None
            except BibliographError:
                return None

        by_library: dict[str, dict[str, str]] = {}
        for each in objects:
            own, _, own_key = each.rpartition("/")
            by_library.setdefault(own or library, {})[own_key] = each
        targets: dict[str, Target] = {}
        for library_id, keys in by_library.items():
            name = libraries[library_id].name if library_id in libraries and library_id != library else ""
            targets |= _targets(library_id, name, opened(library_id), keys)
        return Links(items=targets, names=self._names(content, iris), incoming=incoming)

    @get("/libraries/{library}/found", Permission.VIEW)
    def find_items(
        self,
        library: str,
        user: CurrentUser,
        text: Annotated[str, Query(max_length=1000)] = "",
        keys: Annotated[list[str], Query(max_length=100)] = [],  # noqa: B006
    ) -> list[Target]:
        """Items to choose from: those with these keys, or else what a search finds. Without a text, those that were changed last."""
        content = self.context.service(LibraryStore).open(library, user)
        if keys:
            return [_target(library, "", item, content.schema) for item in content.get(keys)]
        sort = SortKey.CREATORS if text.strip() else SortKey.MODIFIED
        query = ItemQuery(search=text, sort=sort, descending=sort is SortKey.MODIFIED, limit=FOUND)
        page = content.find(query)
        return [
            Target(
                state=TargetState.KNOWN,
                library=library,
                key=row.key,
                label=_label(row.creators, row.year, row.title),
            )
            for row in page.items
        ]

    def _names(self, content: LibraryContent, iris: set[str]) -> dict[str, str]:
        if not iris:
            return {}
        names = {
            iri: entity.name
            for authorities in self.context.services(Authorities)
            for iri, entity in authorities.names(iris).items()
        }
        return names | {entity.pid: entity.name for entity in content.entities() if entity.pid in iris}


def is_mutual(statement: Statement) -> bool:
    """Whether a statement says the same at both ends, and nothing more."""
    is_related = statement.predicate == RELATED and statement.kind is ObjectKind.ITEM
    return is_related and not statement.subject and not statement.qualifiers


def _incoming(library: str, key: str, access: LibraryAccess, content: LibraryContent) -> Iterable[Incoming]:
    """The statements of a library that point to an item."""
    objects = {f"{library}/{key}"} | ({key} if access.id == library else set())
    name = access.name if access.id != library else ""
    for item in content.referring(list(objects)):
        for statement in item.statements:
            if statement.kind is ObjectKind.ITEM and statement.object in objects:
                yield Incoming(source=_target(access.id, name, item, content.schema), statement=statement)


def _targets(library: str, name: str, content: LibraryContent | None, keys: Mapping[str, str]) -> dict[str, Target]:
    """Items of one library.

    Args:
        library: ID of the library
        name: Its name
        content: Null if the user cannot open it
        keys: The objects of statements, by the keys of the items
    """
    if content is None:
        return {each: Target(state=TargetState.HIDDEN) for each in keys.values()}
    found = {item.key: _target(library, name, item, content.schema) for item in content.get(list(keys))}
    missing = Target(state=TargetState.MISSING, library=library, library_name=name)
    return {each: found.get(key, missing) for key, each in keys.items()}


def _target(library: str, name: str, item: Item, schema: Schema) -> Target:
    def value(base: str) -> str:
        return item.fields.get(schema.field_for(item.type, base) or "", "")

    names = [creator.name for creator in item.creators if creator.role == item.creators[0].role]
    creators = "; ".join(names[:SHOWN_CREATORS]) + (" et al." if len(names) > SHOWN_CREATORS else "")
    year = _YEAR.search(value("date"))
    return Target(
        state=TargetState.TRASHED if item.trashed else TargetState.KNOWN,
        library=library,
        library_name=name,
        key=item.key,
        label=_label(creators, year.group() if year else "", value("title")),
    )


def _label(creators: str, year: str, title: str) -> str:
    """An item in one line, for example `Smith, Jane (1990): Title`."""
    start = " ".join(part for part in (creators, f"({year})" if year else "") if part)
    return ": ".join(part for part in (start, title) if part)
