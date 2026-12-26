"""Triples with what is said about them, before they are written in a format."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from pyoxigraph import BlankNode, Literal, NamedNode, Triple

RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"

Node = NamedNode | BlankNode
Term = NamedNode | BlankNode | Literal


@dataclass(frozen=True)
class Fact:
    """A triple."""

    subject: Node
    predicate: NamedNode
    object: Term | tuple[Term, ...]
    """Several terms are a list, which has an order"""
    id: NamedNode | None = None
    """What the qualifiers are said about"""
    qualifiers: tuple[tuple[NamedNode, Term], ...] = ()


def rdf(name: str) -> NamedNode:
    """A term of RDF itself."""
    return NamedNode(RDF + name)


def without_qualifiers(facts: Iterable[Fact]) -> Iterator[Fact]:
    """The same with qualifiers in the way of RDF 1.1: an `rdf:Statement` beside the triple."""
    for fact in facts:
        yield Fact(fact.subject, fact.predicate, fact.object)
        if fact.id and not isinstance(fact.object, tuple):
            yield Fact(fact.id, rdf("type"), rdf("Statement"))
            yield Fact(fact.id, rdf("subject"), fact.subject)
            yield Fact(fact.id, rdf("predicate"), fact.predicate)
            yield Fact(fact.id, rdf("object"), fact.object)
            for predicate, value in fact.qualifiers:
                yield Fact(fact.id, predicate, value)


def triples(facts: Iterable[Fact]) -> Iterator[Triple]:
    """The triples of RDF 1.1."""
    lists = 0
    for fact in without_qualifiers(facts):
        if not isinstance(fact.object, tuple):
            yield Triple(fact.subject, fact.predicate, fact.object)
            continue
        lists += 1
        nodes: list[Node] = [BlankNode(f"list{lists}-{number}") for number in range(len(fact.object))]
        nodes.append(rdf("nil"))
        yield Triple(fact.subject, fact.predicate, nodes[0])
        for number, value in enumerate(fact.object):
            yield Triple(nodes[number], rdf("first"), value)
            yield Triple(nodes[number], rdf("rest"), nodes[number + 1])
