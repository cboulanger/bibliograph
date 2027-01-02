"""Translates items into triples: the relations, and the normal fields with BIBO and Dublin Core Terms.

There are two forms. The export is for other programs: names are at the node of a person, journal or place. For queries,
such a node is the same in all items, so what is true only for one item, such as the printed name, is said about the link.

The terms of BIBO were compared with https://www.dublincore.org/specifications/bibo/bibo/ on 2026-12-26. Fields without a
suitable term are left out.
"""

import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from datetime import date

from bibliograph.plugin_api import (
    NAMESPACE,
    Item,
    ObjectKind,
    PrivatePredicates,
    Qualifier,
    Schema,
    ShownCreator,
    WorkId,
    doi_of,
    isbn_of,
    issn_pid,
    work_address,
    work_id,
)
from pyoxigraph import BlankNode, Literal, NamedNode

from .addresses import Addresses, node
from .facts import Fact, Node, Term, split

BIBO = "http://purl.org/ontology/bibo/"
DC = "http://purl.org/dc/elements/1.1/"
DCTERMS = "http://purl.org/dc/terms/"
DCMITYPE = "http://purl.org/dc/dcmitype/"
FOAF = "http://xmlns.com/foaf/0.1/"
OWL = "http://www.w3.org/2002/07/owl#"
RELATORS = "http://id.loc.gov/vocabulary/relators/"
XSD = "http://www.w3.org/2001/XMLSchema#"

PREFIXES = {
    "bf": "http://id.loc.gov/ontologies/bibframe/",
    "bg": NAMESPACE,
    "bibo": BIBO,
    "cito": "http://purl.org/spar/cito/",
    "dc": DC,
    "dcmitype": DCMITYPE,
    "dcterms": DCTERMS,
    "foaf": FOAF,
    "owl": OWL,
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "relators": RELATORS,
    "schema": "http://schema.org/",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "xsd": XSD,
}

TYPES = {
    "artwork": "bibo:Image",
    "audioRecording": "bibo:AudioDocument",
    "bill": "bibo:Bill",
    "blogPost": "bibo:Article",
    "book": "bibo:Book",
    "bookSection": "bibo:Chapter",
    "case": "bibo:LegalCaseDocument",
    "computerProgram": "dcmitype:Software",
    "conferencePaper": "bibo:AcademicArticle",
    "dataset": "dcmitype:Dataset",
    "dictionaryEntry": "bibo:DocumentPart",
    "email": "bibo:Email",
    "encyclopediaArticle": "bibo:Article",
    "film": "bibo:Film",
    "instantMessage": "bibo:PersonalCommunicationDocument",
    "journalArticle": "bibo:AcademicArticle",
    "letter": "bibo:Letter",
    "magazineArticle": "bibo:Article",
    "manuscript": "bibo:Manuscript",
    "map": "bibo:Map",
    "newspaperArticle": "bibo:Article",
    "patent": "bibo:Patent",
    "podcast": "bibo:AudioDocument",
    "preprint": "bibo:Article",
    "presentation": "bibo:Slideshow",
    "radioBroadcast": "bibo:AudioDocument",
    "report": "bibo:Report",
    "standard": "bibo:Standard",
    "statute": "bibo:Statute",
    "thesis": "bibo:Thesis",
    "tvBroadcast": "bibo:AudioVisualDocument",
    "videoRecording": "bibo:AudioVisualDocument",
    "webpage": "bibo:Webpage",
}
"""All others are a `bibo:Document`. In BIBO, hearings and interviews are events and not documents"""

CONTAINERS = {
    "blogPost": "bibo:Website",
    "bookSection": "bibo:Book",
    "conferencePaper": "bibo:Proceedings",
    "dictionaryEntry": "bibo:ReferenceSource",
    "encyclopediaArticle": "bibo:ReferenceSource",
    "journalArticle": "bibo:Journal",
    "magazineArticle": "bibo:Magazine",
    "newspaperArticle": "bibo:Newspaper",
    "webpage": "bibo:Website",
}
"""What an item of a type is a part of"""

TEXTS = {
    "title": "dcterms:title",
    "abstractNote": "dcterms:abstract",
    "shortTitle": "bibo:shortTitle",
    "volume": "bibo:volume",
    "issue": "bibo:issue",
    "number": "bibo:number",
    "edition": "bibo:edition",
    "pages": "bibo:pages",
    "numPages": "bibo:numPages",
    "numberOfVolumes": "bibo:numVolumes",
    "section": "bibo:section",
    "PMID": "bibo:pmid",
    "language": "dc:language",
    "rights": "dc:rights",
    "type": "dc:type",
}
"""General fields whose value is a text"""

ROLES = {
    "editor": "bibo:editor",
    "translator": "bibo:translator",
    "director": "bibo:director",
    "producer": "bibo:producer",
    "recipient": "bibo:recipient",
}
"""Roles with a term of their own. Otherwise, the main role of the type is the creator, and others have contributed"""

OF_CONTAINER = {"bookAuthor": "dcterms:creator"}
OF_SERIES = {"seriesEditor": "bibo:editor"}
NOT_INVOLVED = ("reviewedAuthor",)
"""Roles of those who have not contributed to the item itself"""

_DATE = re.compile(r"[0-9]{4}(-[0-9]{2}(-[0-9]{2})?)?")


def term(short: str) -> NamedNode:
    """The full address of a short form such as `bibo:Book`."""
    prefix, _, name = short.partition(":")
    return NamedNode(PREFIXES[prefix] + name)


def describe(items: Iterable[Item], schema: Schema, addresses: Addresses) -> Iterator[Fact]:
    """Everything that is known about items, except notes, attachments, tags of the record and shelf marks."""
    for item in items:
        yield from _Description(item, schema, addresses).facts()
        yield from relations(item, addresses)


@dataclass(frozen=True)
class Use:
    """An entry that an item mentions."""

    pids: tuple[str, ...]
    """All stand for the same"""
    name: str = ""
    """As printed. Empty in relations, which have only addresses"""
    named_by: str = ""
    """The predicate for such names"""


@dataclass
class Described:
    """An item in the form for queries, or the private part of one."""

    facts: list[Fact] = field(default_factory=list)
    """What is said about the item and the nodes without an address that belong to it"""
    others: list[Fact] = field(default_factory=list)
    """What the item says about something else, such as a person"""
    uses: list[Use] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    """Nodes without an address about which `facts` says something, although the item itself does not lead to them there"""


def describe_for_queries(
    item: Item,
    schema: Schema,
    addresses: Addresses,
    library: str,
    chosen: Callable[[str], str],
    private: PrivatePredicates,
) -> tuple[Described, Described]:
    """Everything that is known about an item, with nodes that it shares with other items.

    Args:
        item: The item
        schema: Types and fields
        addresses: The addresses of items
        library: ID of the library. Nodes without an address are different in each library
        chosen: The address that stands for an entry, if there are several
        private: What only some users may query

    Returns:
        What all may query, and the private part
    """
    normal = _ForQueries(item, schema, addresses, library, chosen)
    itself = node(addresses.of(item.key))
    facts, others = split(normal.facts(), itself)
    public, hidden = Described(facts, others, normal.uses), Described()

    def shared(term: Term, stated: Qualifier | None, target: Described) -> Term:
        if not isinstance(term, NamedNode) or (stated and stated.kind is not ObjectKind.IRI):
            return term
        iri = stated.object if stated else term.value
        target.uses.append(Use((iri,)))
        return node(chosen(iri))

    for number, stated in enumerate(item.statements):
        [fact] = relations(item.model_copy(update={"statements": [stated]}), addresses)
        target = hidden if stated.predicate in private else public
        subject = shared(node(stated.subject), None, target) if stated.subject else fact.subject
        assert not isinstance(fact.object, tuple) and not isinstance(subject, Literal)
        qualifiers: list[tuple[NamedNode, Term]] = []
        private_qualifiers: list[tuple[NamedNode, Term]] = []
        for (predicate, value), qualifier in zip(fact.qualifiers, stated.qualifiers, strict=True):
            is_private = target is public and qualifier.predicate in private
            values = private_qualifiers if is_private else qualifiers
            values.append((predicate, shared(value, qualifier, hidden if is_private else target)))
        # The ID of the statement is not used, because copies of an item can have the same one
        name = BlankNode(f"r{library}.{item.key}.{number}")
        said = Fact(
            subject,
            fact.predicate,
            shared(fact.object, stated, target),
            name if qualifiers else None,
            tuple(qualifiers),
        )
        (target.facts if subject == itself else target.others).append(said)
        if private_qualifiers:
            about = [Fact(name, predicate, value) for predicate, value in private_qualifiers]
            if not qualifiers:
                about = [replace(said, id=name, qualifiers=tuple(private_qualifiers), is_elsewhere=True)]
            if subject == itself:
                hidden.facts += about
                hidden.names.append(name.value)
            else:
                hidden.others += about
    return public, hidden


def relations(item: Item, addresses: Addresses) -> Iterator[Fact]:
    """The statements of an item."""
    own = node(addresses.of(item.key))
    for each in item.statements:
        yield Fact(
            node(each.subject) if each.subject else own,
            node(each.predicate),
            _object(each, addresses),
            node(each.id) if each.id and each.qualifiers else None,
            tuple((node(qualifier.predicate), _object(qualifier, addresses)) for qualifier in each.qualifiers),
        )


def _object(stated: Qualifier, addresses: Addresses) -> Term:
    if stated.kind is ObjectKind.ITEM:
        return node(addresses.of(stated.object))
    if stated.kind is ObjectKind.IRI:
        return node(stated.object)
    return literal(stated)


def literal(stated: Qualifier) -> Literal:
    """The text of a statement."""
    if stated.language:
        return Literal(stated.object, language=stated.language)
    return Literal(stated.object, datatype=node(stated.datatype)) if stated.datatype else Literal(stated.object)


def date_literal(text: str) -> Literal:
    """A date with the type that fits it, or else a text as it is printed."""
    match = _DATE.fullmatch(text.strip())
    if not match:
        return Literal(text)
    parts = [int(part) for part in match.group().split("-")]
    try:
        date(parts[0], *[*parts[1:], 1, 1][:2])
    except ValueError:
        return Literal(text)
    return Literal(match.group(), datatype=NamedNode(XSD + ("gYear", "gYearMonth", "date")[len(parts) - 1]))


class _Description:
    """The normal fields of one item, as they are exported."""

    def __init__(self, item: Item, schema: Schema, addresses: Addresses):
        self._item = item
        self._schema = schema
        self._node = node(addresses.of(item.key))
        self._facts: list[Fact] = []

    def facts(self) -> list[Fact]:
        """All of them."""
        item = self._item
        self._add(self._node, "rdf:type", term(TYPES.get(item.type, "bibo:Document")))
        for base, predicate in TEXTS.items():
            self._add_text(self._node, predicate, self._value(base))
        if self._value("date"):
            self._add(self._node, "dcterms:issued", date_literal(self._value("date")))
        doi = self._value("DOI")
        self._add_text(self._node, "bibo:doi", doi_of(doi) or doi)
        address = work_address(work_id(WorkId.DOI, doi) or "")
        if address:
            # Relations of other items can point to it, for example if they cite the publication
            self._add(self._node, "schema:sameAs", node(address))
        url = self._value("url").strip()
        if url.startswith(("https://", "http://")):
            self._add(self._node, "foaf:page", node(url))
        for tag in item.tags:
            self._add_text(self._node, "dc:subject", tag)
        container = self._add_container()
        series = self._add_series(container)
        self._add_creators(container, series)
        self._add_organizations()
        self._add_linked("rights", "dcterms:license", "dcterms:LicenseDocument")
        self._add_linked("language", "dcterms:language", "dcterms:LinguisticSystem")
        return self._facts

    def _value(self, base: str) -> str:
        return self._item.fields.get(self._schema.field_for(self._item.type, base) or "", "")

    def _pids(self, base: str) -> list[str]:
        return self._item.pids.get(self._schema.field_for(self._item.type, base) or "", [])

    def _add(self, subject: Node, predicate: str, value: Term | tuple[Term, ...]) -> None:
        self._facts.append(Fact(subject, term(predicate), value))

    def _add_text(self, subject: Node, predicate: str, text: str) -> None:
        if text.strip():
            self._add(subject, predicate, Literal(text))

    def _unnamed(self, role: str) -> BlankNode:
        """A node without an address. It is never the same as one of another item, even if the names are the same."""
        return BlankNode(f"b{self._item.key}-{role}")

    def _named(self, pids: Sequence[str], role: str, name: str, named_by: str) -> Node:
        """The node for a name: one of its identifiers, with the others beside it, or one without an address.

        The first in the order of the alphabet is used, so that it does not depend on the order in this item.
        """
        if not pids:
            return self._unnamed(role)
        first, *others = [node(pid) for pid in sorted(pids)]
        for other in others:
            self._add(first, "owl:sameAs", other)
        return first

    def _add_name(self, subject: Node, predicate: str, text: str) -> None:
        """A name as it is printed in the item."""
        self._add_text(subject, predicate, text)

    def _link(
        self, subject: Node, predicate: str, target: Node, name: str = "", position: int = 0, role: str = ""
    ) -> None:
        """The connection with a node that has a name. The export leaves the details out.

        Args:
            subject: The item, or the book or series that it belongs to
            predicate: What the node is for it
            target: The node
            name: The printed name
            position: The place among the persons, from 1
            role: What the person has done, if the predicate does not say it
        """
        self._add(subject, predicate, target)

    def _add_container(self) -> Node | None:
        """The journal, book or website that the item is a part of."""
        title = self._value("publicationTitle")
        issn = issn_pid(self._value("ISSN"))
        kind = CONTAINERS.get(self._item.type)
        if not title and not (issn and kind == "bibo:Journal"):
            self._add_isbn(self._node)
            self._add_text(self._node, "bibo:issn", self._value("ISSN"))
            return None
        pids = self._pids("publicationTitle") or ([issn] if issn and kind == "bibo:Journal" else [])
        container = self._named(pids, "container", title, "dcterms:title")
        self._link(self._node, "dcterms:isPartOf", container, title)
        self._add(container, "rdf:type", term(kind or "bibo:Document"))
        self._add_name(container, "dcterms:title", title)
        self._add_isbn(container)
        self._add_text(container, "bibo:issn", issn.removeprefix("urn:issn:") if issn else self._value("ISSN"))
        return container

    def _add_isbn(self, subject: Node) -> None:
        text = self._value("ISBN")
        found = [isbn_of(text)] if isbn_of(text) else [isbn_of(part) for part in re.split(r"[\s,;]", text)]
        for isbn in found:
            if isbn:
                self._add(subject, f"bibo:isbn{len(isbn)}", Literal(isbn))

    def _add_series(self, container: Node | None) -> Node | None:
        title = self._value("series") or self._value("seriesTitle")
        if not title:
            return None
        series = self._unnamed("series")
        self._add(container or self._node, "dcterms:isPartOf", series)
        self._add(series, "rdf:type", term("bibo:Series"))
        self._add_text(series, "dcterms:title", title)
        return series

    def _add_creators(self, container: Node | None, series: Node | None) -> None:
        info = self._schema.types.get(self._item.type)
        main = info.creators[0] if info and info.creators and info.creators[0] != "contributor" else ""
        lists: dict[str, list[Term]] = {"bibo:authorList": [], "bibo:editorList": []}
        for number, creator in enumerate(self._item.creators, 1):
            role = creator.role
            if role in NOT_INVOLVED:
                continue
            of_other = {**dict.fromkeys(OF_CONTAINER, container), **dict.fromkeys(OF_SERIES, series)}
            subject = of_other.get(role, self._node)
            if subject is None:
                continue
            special = {**ROLES, **OF_CONTAINER, **OF_SERIES}
            predicate = "dcterms:creator" if role == main else special.get(role, "dcterms:contributor")
            name = f"{creator.given or ''} {creator.family}".strip()
            agent = self._named(creator.pids, f"creator{number}", name, "foaf:name")
            unclear = role if predicate == "dcterms:contributor" and role != "contributor" else ""
            self._link(subject, predicate, agent, name, number, unclear)
            self._add_agent(agent, creator)
            if role == main:
                lists["bibo:authorList"].append(agent)
            elif role == "editor":
                lists["bibo:editorList"].append(agent)
        self._add_order(lists)

    def _add_order(self, lists: dict[str, list[Term]]) -> None:
        for predicate, agents in lists.items():
            if len(agents) > 1:  # Triples have no order
                self._add(self._node, predicate, tuple(agents))

    def _add_agent(self, agent: Node, creator: ShownCreator) -> None:
        """Names are those that are printed."""
        if creator.given is None:
            self._add(agent, "rdf:type", term("foaf:Agent"))
            self._add_name(agent, "foaf:name", creator.family)
            return
        self._add(agent, "rdf:type", term("foaf:Person"))
        self._add_name(agent, "foaf:name", f"{creator.given} {creator.family}".strip())
        self._add_name(agent, "foaf:familyName", creator.family)
        self._add_name(agent, "foaf:givenName", creator.given)

    def _add_organizations(self) -> None:
        """Publishers, archives and the like, and places."""
        self._add_organization("publisher", "dcterms:publisher")
        self._add_organization("authority", "bibo:court" if self._item.type == "case" else "bibo:issuer")
        self._add_organization("archive", "relators:rps")
        if self._value("place"):
            name = self._value("place")
            place = self._named(self._pids("place"), "place", name, "rdfs:label")
            self._link(self._node, "relators:pup", place, name)
            self._add(place, "rdf:type", term("dcterms:Location"))
            self._add_name(place, "rdfs:label", name)
        conference = self._item.fields.get("conferenceName") or self._item.fields.get("meetingName", "")
        if conference:
            event = self._unnamed("event")
            self._add(self._node, "bibo:presentedAt", event)
            self._add(event, "rdf:type", term("bibo:Conference"))
            self._add_text(event, "dcterms:title", conference)

    def _add_organization(self, base: str, predicate: str) -> None:
        name = self._value(base)
        if name:
            organization = self._named(self._pids(base), base, name, "foaf:name")
            self._link(self._node, predicate, organization, name)
            self._add(organization, "rdf:type", term("foaf:Organization"))
            self._add_name(organization, "foaf:name", name)

    def _add_linked(self, base: str, predicate: str, kind: str) -> None:
        """The entry for a field whose text is in `TEXTS`, because without a link it can be any remark."""
        name, pids = self._value(base), self._pids(base)
        if name and pids:
            entry = self._named(pids, base, name, "rdfs:label")
            self._link(self._node, predicate, entry, name)
            self._add(entry, "rdf:type", term(kind))
            self._add_name(entry, "rdfs:label", name)


class _ForQueries(_Description):
    """The same in the form for queries."""

    def __init__(
        self, item: Item, schema: Schema, addresses: Addresses, library: str, chosen: Callable[[str], str]
    ) -> None:
        super().__init__(item, schema, addresses)
        self.uses: list[Use] = []
        self._library = library
        self._chosen = chosen
        self._links = 0

    def _unnamed(self, role: str) -> BlankNode:
        return BlankNode(f"b{self._library}.{self._item.key}.{role}")

    def _named(self, pids: Sequence[str], role: str, name: str, named_by: str) -> Node:
        if not pids:
            return self._unnamed(role)
        self.uses.append(Use(tuple(pids), name, named_by))
        return node(self._chosen(pids[0]))

    def _add_name(self, subject: Node, predicate: str, text: str) -> None:
        """An entry has the name of its authority file. The printed one is at the link."""
        if isinstance(subject, BlankNode):
            self._add_text(subject, predicate, text)

    def _add_order(self, lists: dict[str, list[Term]]) -> None:
        """The links have the positions."""

    def _link(
        self, subject: Node, predicate: str, target: Node, name: str = "", position: int = 0, role: str = ""
    ) -> None:
        said: list[tuple[NamedNode, Term]] = []
        if name and (position or isinstance(target, NamedNode)):
            said.append((term("schema:name"), Literal(name)))
        if position:
            said.append((term("schema:position"), Literal(position)))
        if role:
            said.append((term("schema:roleName"), Literal(role)))
        self._links += 1
        about = BlankNode(f"l{self._library}.{self._item.key}.{self._links}") if said else None
        self._facts.append(Fact(subject, term(predicate), target, about, tuple(said)))
