"""What the graph for queries knows about the entries that names are linked with: persons, journals, places and others."""

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise

from bibliograph.plugin_api import Authorities, Entity, EntityKind, ObjectKind, Statement
from pyoxigraph import Literal, NamedNode

from .addresses import node
from .describe import Use, term
from .facts import Fact

TYPES = {
    EntityKind.PERSON: "foaf:Person",
    EntityKind.ORGANIZATION: "foaf:Organization",
    EntityKind.PUBLISHER: "foaf:Organization",
    EntityKind.JOURNAL: "bibo:Journal",
    EntityKind.PLACE: "dcterms:Location",
    EntityKind.LICENSE: "dcterms:LicenseDocument",
    EntityKind.LANGUAGE: "dcterms:LinguisticSystem",
    EntityKind.CATALOG: "schema:DataCatalog",
}
NAMED_BY = {
    EntityKind.JOURNAL: "dcterms:title",
    EntityKind.PLACE: "rdfs:label",
    EntityKind.LICENSE: "rdfs:label",
    EntityKind.LANGUAGE: "rdfs:label",
}
"""The predicate for the name. All others have a `foaf:name`"""
LABEL = term("rdfs:label")


@dataclass(frozen=True)
class Known:
    """What the authority files know about an entry."""

    entity: Entity | None = None
    others: tuple[str, ...] = ()
    """Other identifiers for the same"""
    facts: tuple[Statement, ...] = ()


NOTHING = Known()


class Representatives:
    """Which address stands for a person or anything else that has several.

    Two addresses are the same only if a user has linked one name with both.
    """

    def __init__(self, groups: Iterable[Sequence[str]] = ()):
        self._above: dict[str, str] = {}
        for group in groups:
            self.join(group)

    def __call__(self, iri: str) -> str:
        """The first in the order of the alphabet, which does not depend on the order in an item."""
        while (above := self._above.get(iri, iri)) != iri:
            iri = above
        return iri

    def join(self, group: Sequence[str]) -> None:
        """These all stand for the same, and so does everything that they stood for before."""
        for one, other in pairwise(group):
            first, second = sorted((self(one), self(other)))
            if first != second:
                self._above[second] = first


class Entries:
    """The names and identifiers of entries, remembered from one query to the next."""

    def __init__(self, authorities: Callable[[], Sequence[Authorities]]):
        self._authorities = authorities
        self._known: dict[str, Known] = {}

    def forget(self, pids: Iterable[str]) -> None:
        """Ask again for some of them, or for all if none is named."""
        named = list(pids)
        if not named:
            self._known.clear()
        for pid in named:
            self._known.pop(pid, None)

    def look_up(self, pids: Iterable[str]) -> Mapping[str, Known]:
        """What the authority files know."""
        missing = [pid for pid in pids if pid not in self._known]
        for service in self._authorities() if missing else ():
            names = service.names(missing)
            facts = service.facts(missing)
            for pid in missing:
                others = tuple(other for other in service.equivalents(pid) if other != pid)
                self._known[pid] = Known(names.get(pid), others, tuple(facts.get(pid, ())))
        return self._known


def describe_entries(
    uses: Iterable[Use],
    own: Mapping[str, Entity],
    known: Mapping[str, Known],
    chosen: Representatives,
) -> Iterator[Fact]:
    """What is known about all entries that a library uses.

    Args:
        uses: Where items mention them
        own: What the library itself knows about them
        known: What the authority files know about them
        chosen: The address that stands for an entry
    """
    printed: dict[str, Use] = {}
    members: dict[str, set[str]] = {}
    for use in uses:
        for pid in use.pids:
            members.setdefault(chosen(pid), set()).add(pid)
        if use.name:
            printed.setdefault(chosen(use.pids[0]), use)
    for first, pids in sorted(members.items()):
        subject = node(first)
        ordered = sorted(pids)
        entities = [entity for pid in ordered if (entity := known.get(pid, NOTHING).entity)]
        others = [own[pid] for pid in ordered if pid in own]
        for kind in dict.fromkeys(TYPES[entity.kind] for entity in (*entities, *others)):
            yield Fact(subject, term("rdf:type"), term(kind))
        names = [(NAMED_BY.get(entity.kind, "foaf:name"), entity.name) for entity in (*entities, *others)]
        if not names and first in printed:
            names = [(printed[first].named_by, printed[first].name)]
        if names:
            predicate, name = names[0]
            yield Fact(subject, term(predicate), Literal(name))
            for other in dict.fromkeys(other for _, other in names if other != name):
                yield Fact(subject, term("skos:altLabel"), Literal(other))
        for note in dict.fromkeys(entity.note for entity in (*entities, *others) if entity.note):
            yield Fact(subject, term("rdfs:comment"), Literal(note))
        for pid in ordered:
            if pid.startswith("urn:issn:"):
                yield Fact(subject, term("bibo:issn"), Literal(pid.removeprefix("urn:issn:")))
            if pid != first:
                yield Fact(subject, term("owl:sameAs"), node(pid))
        said = {chosen(other) for pid in ordered for other in known.get(pid, NOTHING).others}
        for other in sorted(said - {first}):
            yield Fact(subject, term("skos:exactMatch"), node(other))
        for pid in ordered:
            for stated in known.get(pid, NOTHING).facts:
                about = chosen(stated.subject) if stated.subject else first
                # An entry that items mention has its name already
                if stated.subject and about in members and stated.predicate == LABEL.value:
                    continue
                yield Fact(node(about), NamedNode(stated.predicate), _object(stated, chosen))


def _object(stated: Statement, chosen: Representatives) -> NamedNode | Literal:
    if stated.kind is ObjectKind.IRI:
        return node(chosen(stated.object))
    datatype = NamedNode(stated.datatype) if stated.datatype else None
    return Literal(stated.object, datatype=datatype, language=stated.language or None)
