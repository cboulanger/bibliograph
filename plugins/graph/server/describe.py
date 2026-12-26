"""Translates items into triples: the relations, and the normal fields with BIBO and Dublin Core Terms.

The terms of BIBO were compared with https://www.dublincore.org/specifications/bibo/bibo/ on 2026-12-26. Fields without a
suitable term are left out.
"""

import re
from collections.abc import Iterable, Iterator, Sequence
from datetime import date

from bibliograph.plugin_api import Item, ObjectKind, Qualifier, Schema, ShownCreator, doi_of, isbn_of, issn_pid
from pyoxigraph import BlankNode, Literal, NamedNode

from .addresses import Addresses, node
from .facts import Fact, Node, Term

BIBO = "http://purl.org/ontology/bibo/"
DC = "http://purl.org/dc/elements/1.1/"
DCTERMS = "http://purl.org/dc/terms/"
DCMITYPE = "http://purl.org/dc/dcmitype/"
FOAF = "http://xmlns.com/foaf/0.1/"
OWL = "http://www.w3.org/2002/07/owl#"
RELATORS = "http://id.loc.gov/vocabulary/relators/"
XSD = "http://www.w3.org/2001/XMLSchema#"

PREFIXES = {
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
    """The normal fields of one item."""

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
        url = self._value("url").strip()
        if url.startswith(("https://", "http://")):
            self._add(self._node, "foaf:page", node(url))
        for tag in item.tags:
            self._add_text(self._node, "dc:subject", tag)
        container = self._add_container()
        series = self._add_series(container)
        self._add_creators(container, series)
        self._add_organizations()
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

    def _named(self, pids: Sequence[str], role: str) -> Node:
        """The node for a name: the first of its identifiers, with the others beside it, or one without an address."""
        if not pids:
            return self._unnamed(role)
        first, *others = [node(pid) for pid in pids]
        for other in others:
            self._add(first, "owl:sameAs", other)
        return first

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
        container = self._named(pids, "container")
        self._add(self._node, "dcterms:isPartOf", container)
        self._add(container, "rdf:type", term(kind or "bibo:Document"))
        self._add_text(container, "dcterms:title", title)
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
            agent = self._named(creator.pids, f"creator{number}")
            self._add(subject, predicate, agent)
            self._add_agent(agent, creator)
            if role == main:
                lists["bibo:authorList"].append(agent)
            elif role == "editor":
                lists["bibo:editorList"].append(agent)
        for predicate, agents in lists.items():
            if len(agents) > 1:  # Triples have no order
                self._add(self._node, predicate, tuple(agents))

    def _add_agent(self, agent: Node, creator: ShownCreator) -> None:
        """Names are those that are printed."""
        if creator.given is None:
            self._add(agent, "rdf:type", term("foaf:Agent"))
            self._add_text(agent, "foaf:name", creator.family)
            return
        self._add(agent, "rdf:type", term("foaf:Person"))
        self._add_text(agent, "foaf:name", f"{creator.given} {creator.family}".strip())
        self._add_text(agent, "foaf:familyName", creator.family)
        self._add_text(agent, "foaf:givenName", creator.given)

    def _add_organizations(self) -> None:
        """Publishers and the like, and places."""
        self._add_organization("publisher", "dcterms:publisher")
        self._add_organization("authority", "bibo:court" if self._item.type == "case" else "bibo:issuer")
        if self._value("place"):
            place = self._named(self._pids("place"), "place")
            self._add(self._node, "relators:pup", place)
            self._add(place, "rdf:type", term("dcterms:Location"))
            self._add_text(place, "rdfs:label", self._value("place"))
        conference = self._item.fields.get("conferenceName") or self._item.fields.get("meetingName", "")
        if conference:
            event = self._unnamed("event")
            self._add(self._node, "bibo:presentedAt", event)
            self._add(event, "rdf:type", term("bibo:Conference"))
            self._add_text(event, "dcterms:title", conference)

    def _add_organization(self, base: str, predicate: str) -> None:
        name = self._value(base)
        if name:
            organization = self._named(self._pids(base), base)
            self._add(self._node, predicate, organization)
            self._add(organization, "rdf:type", term("foaf:Organization"))
            self._add_text(organization, "foaf:name", name)
