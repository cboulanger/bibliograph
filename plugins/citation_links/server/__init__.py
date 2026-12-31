"""What the pages "Citing" and "Cited by" of the editor list.

Citations are statements of the citing item, see `is_citation`. References that were found in PDFs are listed too, although they
are no statements yet, see `KeptReferences`.
"""

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from enum import StrEnum
from typing import Annotated

from bibliograph.plugin_api import (
    CurrentUser,
    Iri,
    KeptReference,
    KeptReferences,
    LibraryStore,
    LinkedItems,
    NotFound,
    ObjectKind,
    Permission,
    RecordState,
    ReferenceState,
    Target,
    TargetState,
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
_RECORD_ORDER = (
    RecordState.SUGGESTED,
    RecordState.FOUND,
    RecordState.OPEN,
    RecordState.MISSING,
    RecordState.UNSEARCHABLE,
)
"""What needs a decision comes first"""


class Column(StrEnum):
    """Columns by which the lists can be sorted."""

    CREATORS = "creators"
    YEAR = "year"
    TITLE = "title"
    LIBRARY = "library_name"
    PLACES = "places"
    STATE = "state"
    RECORD = "record"


class Publication(BaseModel):
    """The other end of one or more citations."""

    target: Target | None = None
    """Null if it is not an item, but an address or a reference that the library does not have"""
    address: str = ""
    predicates: list[Iri]
    """How it is cited. Usually one. There is none if it was only found in a PDF"""
    reference: KeptReference | None = None
    """What was found in the PDF of the item"""


class Page(BaseModel):
    """A part of a list."""

    total: int
    """How many publications the search has found"""
    items: list[Publication]
    labels: dict[str, dict[str, str]]
    """The names of the predicates, by language, in the direction of the list. Unknown ones are missing"""
    states: dict[ReferenceState, int] = {}
    """How many publications of each state the search has found. It is empty if nothing was found in PDFs"""
    records: dict[RecordState, int] = {}
    """What databases know about the references that the search has found"""
    known: list[int] = []
    """All references that the search has found and whose publications are in the library, but have no relation yet"""
    unknown: list[int] = []
    """The same for publications that are not in the library"""


class Numbers(BaseModel):
    """How many publications are in the lists."""

    citing: int
    cited_by: int


class Wanted(BaseModel):
    """Which part of a list is wanted."""

    search: Annotated[str, Query(max_length=1000)] = ""
    sort: Column = Column.CREATORS
    descending: bool = False
    states: Annotated[list[ReferenceState], Query(max_length=len(ReferenceState))] = []
    """Only publications with one of these states. Empty: all"""
    records: Annotated[list[RecordState], Query(max_length=len(RecordState))] = []
    """Only references about which databases know this. Empty: all"""
    offset: Annotated[int, Query(ge=0)] = 0
    limit: Annotated[int, Query(ge=1, le=MAX_ROWS)] = 50


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @get("/libraries/{library}/items/{key}/numbers", Permission.VISIT)
    def count(self, library: str, key: str, user: CurrentUser) -> Numbers:
        """How long both lists are."""
        linked = self._linked(library, user)
        citing = self._publications_cited(linked, library, key, user)
        return Numbers(citing=len(citing), cited_by=len(self._publications_citing(linked, library, key, user)))

    @get("/libraries/{library}/items/{key}/citing", Permission.VISIT)
    def list_cited(self, library: str, key: str, wanted: Annotated[Wanted, Query()], user: CurrentUser) -> Page:
        """What the item cites."""
        publications = self._publications_cited(self._linked(library, user), library, key, user)
        return self._page(publications, wanted, inverse=False)

    @get("/libraries/{library}/items/{key}/cited-by", Permission.VISIT)
    def list_citing(self, library: str, key: str, wanted: Annotated[Wanted, Query()], user: CurrentUser) -> Page:
        """What cites the item, in all libraries that the user can open."""
        publications = self._publications_citing(self._linked(library, user), library, key, user)
        return self._page(publications, wanted, inverse=True)

    def _publications_cited(self, linked: LinkedItems, library: str, key: str, user: User) -> list[Publication]:
        cited = _cited(linked, library, key)
        found = [each for service in self._kept(user, library) for each in service.cited_by(user, library, key)]
        items = [each for each, (kind, _) in cited.items() if kind is ObjectKind.ITEM]
        targets = linked.targets({*items, *(each.key for each in found if each.state is ReferenceState.KNOWN)})
        publications = {
            each: Publication(target=targets.get(each), address="" if each in targets else each, predicates=predicates)
            for each, (_, predicates) in cited.items()
        }
        for reference in found:
            present = next((each for each in (reference.key, *reference.addresses) if each in cited), None)
            if present is None:
                target = targets.get(reference.key) if reference.state is ReferenceState.KNOWN else None
                publications[f"reference {reference.id}"] = Publication(
                    target=target, predicates=[], reference=reference
                )
            elif publications[present].reference is None:
                publications[present].reference = reference
        return list(publications.values())

    def _publications_citing(self, linked: LinkedItems, library: str, key: str, user: User) -> list[Publication]:
        publications = _citing(linked, key)
        present = {(each.target.library, each.target.key) for each in publications if each.target}
        found = [each for service in self._kept(user, library) for each in service.citing(user, library, key)]
        missing = [f"{other}/{item}" for other, item in found if (other, item) not in present]
        targets = linked.targets(missing).values()
        # Items in the trash cite nothing
        return publications + [
            Publication(target=each, predicates=[]) for each in targets if each.state is TargetState.KNOWN
        ]

    def _kept(self, user: User, library: str) -> Sequence[KeptReferences]:
        """What was found in PDFs is work in progress, so it is only for members of the library."""
        is_member = self.context.access.released(user, library) is None
        return self.context.services(KeptReferences) if is_member else []

    def _linked(self, library: str, user: User) -> LinkedItems:
        libraries = self.context.access.libraries(user, public=True)
        return LinkedItems(self.context.service(LibraryStore), libraries, user, library)

    def _page(self, publications: Sequence[Publication], wanted: Wanted, inverse: bool) -> Page:
        words = wanted.search.casefold().split()
        found = [each for each in publications if _contains(each, words)]
        has_references = any(each.reference for each in publications)
        states = Counter(map(_state, found)) if has_references else {}
        records = Counter(each.reference.record for each in found if each.reference)
        if wanted.states:
            found = [each for each in found if _state(each) in wanted.states]
        if wanted.records:
            found = [each for each in found if each.reference and each.reference.record in wanted.records]
        open_ones: dict[ReferenceState, list[int]] = {}
        for each in found:
            if each.reference:
                open_ones.setdefault(_state(each), []).append(each.reference.id)
        found.sort(key=_sort_key(wanted.sort), reverse=wanted.descending)
        items = found[wanted.offset : wanted.offset + wanted.limit]
        return Page(
            total=len(found),
            items=items,
            labels=self._labels({name for each in items for name in each.predicates}, inverse),
            states=states,
            records=records,
            known=open_ones.get(ReferenceState.KNOWN, []),
            unknown=open_ones.get(ReferenceState.UNKNOWN, []),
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


def _state(publication: Publication) -> ReferenceState:
    if publication.predicates or not publication.reference:
        return ReferenceState.LINKED
    return publication.reference.state


def _contains(publication: Publication, words: Iterable[str]) -> bool:
    target, reference = publication.target, publication.reference
    text = f"{target.label} {target.library_name}" if target else publication.address
    if reference:
        text += f" {reference.creators} {reference.year} {reference.title} {reference.text}"
    text = text.casefold()
    return all(word in text for word in words)


def _sort_key(column: Column) -> Callable[[Publication], tuple[bool, str, str, str]]:
    """What is not known comes last."""

    def key(publication: Publication) -> tuple[bool, str, str, str]:
        target, reference = publication.target, publication.reference
        shown = target or reference
        year, title = (shown.year, shown.title) if shown else ("", publication.address)
        if column is Column.STATE:
            value = str(list(ReferenceState).index(_state(publication)))
        elif column is Column.RECORD:
            value = str(_RECORD_ORDER.index(reference.record)) if reference else ""
        elif column is Column.PLACES:
            # Numbers of footnotes: 9 comes before 10
            value = reference.places[0].rjust(20) if reference and reference.places else ""
        elif column is Column.LIBRARY:
            value = sort_text(target.library_name) if target else ""
        elif shown:
            value = sort_text(getattr(shown, column))
        else:
            value = sort_text(title) if column is Column.TITLE else ""
        # The library of the item has no name here, and is the first one
        is_unknown = not value and not (column is Column.LIBRARY and target and target.library)
        return (is_unknown, value, year, sort_text(title))

    return key
