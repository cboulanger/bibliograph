"""What the pages "Citing" and "Cited by" of the editor list. Citations are statements of the citing item, see `is_citation`."""

from collections.abc import Callable, Iterable, Sequence
from enum import StrEnum
from typing import Annotated

from bibliograph.plugin_api import (
    CurrentUser,
    Iri,
    LibraryStore,
    LinkedItems,
    NotFound,
    ObjectKind,
    Permission,
    Target,
    User,
    Vocabularies,
    get,
    is_citation,
    sort_text,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from fastapi import Query
from pydantic import BaseModel

MAX_ROWS = 200


class Column(StrEnum):
    """Columns by which the lists can be sorted."""

    CREATORS = "creators"
    YEAR = "year"
    TITLE = "title"
    LIBRARY = "library_name"


class Publication(BaseModel):
    """The other end of one or more citations."""

    target: Target | None = None
    """Null if it is not an item but an address"""
    address: str = ""
    predicates: list[Iri]
    """How it is cited. Usually one"""


class Page(BaseModel):
    """A part of a list."""

    total: int
    """How many publications the search has found"""
    items: list[Publication]
    labels: dict[str, dict[str, str]]
    """The names of the predicates, by language, in the direction of the list. Unknown ones are missing"""


class Numbers(BaseModel):
    """How many publications are in the lists."""

    citing: int
    cited_by: int


class Wanted(BaseModel):
    """Which part of a list is wanted."""

    search: Annotated[str, Query(max_length=1000)] = ""
    sort: Column = Column.CREATORS
    descending: bool = False
    offset: Annotated[int, Query(ge=0)] = 0
    limit: Annotated[int, Query(ge=1, le=MAX_ROWS)] = 50


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @get("/libraries/{library}/items/{key}/numbers", Permission.VIEW)
    def count(self, library: str, key: str, user: CurrentUser) -> Numbers:
        """How long both lists are."""
        linked = self._linked(library, user)
        return Numbers(citing=len(_cited(linked, library, key)), cited_by=len(_citing(linked, key)))

    @get("/libraries/{library}/items/{key}/citing", Permission.VIEW)
    def list_cited(self, library: str, key: str, wanted: Annotated[Wanted, Query()], user: CurrentUser) -> Page:
        """What the item cites."""
        linked = self._linked(library, user)
        cited = _cited(linked, library, key)
        targets = linked.targets(each for each, (kind, _) in cited.items() if kind is ObjectKind.ITEM)
        publications = [
            Publication(target=targets.get(each), address="" if each in targets else each, predicates=predicates)
            for each, (_, predicates) in cited.items()
        ]
        return self._page(publications, wanted, inverse=False)

    @get("/libraries/{library}/items/{key}/cited-by", Permission.VIEW)
    def list_citing(self, library: str, key: str, wanted: Annotated[Wanted, Query()], user: CurrentUser) -> Page:
        """What cites the item, in all libraries that the user can open."""
        return self._page(_citing(self._linked(library, user), key), wanted, inverse=True)

    def _linked(self, library: str, user: User) -> LinkedItems:
        return LinkedItems(self.context.service(LibraryStore), self.context.access.libraries(user), user, library)

    def _page(self, publications: Sequence[Publication], wanted: Wanted, inverse: bool) -> Page:
        words = wanted.search.casefold().split()
        found = [each for each in publications if _contains(each, words)]
        found.sort(key=_sort_key(wanted.sort), reverse=wanted.descending)
        items = found[wanted.offset : wanted.offset + wanted.limit]
        return Page(
            total=len(found),
            items=items,
            labels=self._labels({name for each in items for name in each.predicates}, inverse),
        )

    def _labels(self, predicates: set[str], inverse: bool) -> dict[str, dict[str, str]]:
        labels: dict[str, dict[str, str]] = {}
        for service in self.context.services(Vocabularies):
            for vocabulary in service.vocabularies():
                for term in vocabulary.terms:
                    if term.iri in predicates:
                        labels.setdefault(term.iri, term.inverse if inverse else term.labels)
        return labels


def _cited(linked: LinkedItems, library: str, key: str) -> dict[str, tuple[ObjectKind, list[str]]]:
    """What an item cites: kind and predicates by the object. Items of its own library have no `library/` in front."""
    items = linked.content.get([key])
    if not items:
        raise NotFound("This item does not exist any more")
    found: dict[str, tuple[ObjectKind, list[str]]] = {}
    for statement in filter(is_citation, items[0].statements):
        name = statement.object.removeprefix(f"{library}/") if statement.kind is ObjectKind.ITEM else statement.object
        _, predicates = found.setdefault(name, (statement.kind, []))
        if statement.predicate not in predicates:
            predicates.append(statement.predicate)
    return found


def _citing(linked: LinkedItems, key: str) -> list[Publication]:
    found: dict[tuple[str, str], Publication] = {}
    for each in linked.incoming(key):
        if is_citation(each.statement):
            place = (each.source.library, each.source.key)
            publication = found.setdefault(place, Publication(target=each.source, predicates=[]))
            if each.statement.predicate not in publication.predicates:
                publication.predicates.append(each.statement.predicate)
    return list(found.values())


def _contains(publication: Publication, words: Iterable[str]) -> bool:
    target = publication.target
    text = f"{target.label} {target.library_name}" if target else publication.address
    text = text.casefold()
    return all(word in text for word in words)


def _sort_key(column: Column) -> Callable[[Publication], tuple[bool, str, str, str]]:
    """What is not known comes last."""

    def key(publication: Publication) -> tuple[bool, str, str, str]:
        target = publication.target
        if target is None:
            first = publication.address if column is Column.TITLE else ""
            return (not first, sort_text(first), "", publication.address)
        value = sort_text(getattr(target, column))
        # The library of the item has no name here, and is the first one
        is_unknown = not value and (column is not Column.LIBRARY or not target.library)
        return (is_unknown, value, target.year, sort_text(target.title))

    return key
