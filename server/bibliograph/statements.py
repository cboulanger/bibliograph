"""What everybody who stores the statements of items needs: checks, IDs, and the text form N-Triples.

N-Triples has one complete triple in each line, without abbreviations. Other systems can keep it as text, and two versions of
it can be combined line by line. A statement with qualifiers has one line for the triple, one that gives it its ID as in RDF
1.2, and one for each qualifier.
"""

import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from urllib.parse import quote

from pydantic import ValidationError
from pyoxigraph import Literal, NamedNode, RdfFormat, Triple, parse

from bibliograph.library_api import ObjectKind, Qualifier, Statement
from bibliograph.private_predicates import RESERVED

REIFIES = NamedNode("http://www.w3.org/1999/02/22-rdf-syntax-ns#reifies")
_STRING = "http://www.w3.org/2001/XMLSchema#string"


def arrange_statements(statements: Sequence[Statement], before: Sequence[Statement]) -> list[Statement]:
    """The statements without repetitions, and with an ID exactly if they have qualifiers.

    Args:
        statements: What the item shall have
        before: What it has now. A statement that comes without its ID gets the same one again
    """
    used = {statement.id for statement in statements}
    known: dict[str, list[str]] = {}
    for statement in before:
        if statement.id and statement.id not in used:
            known.setdefault(_content(statement), []).append(statement.id)
    result: list[Statement] = []
    plain: set[str] = set()
    for statement in statements:
        qualifiers = [
            each for number, each in enumerate(statement.qualifiers) if each not in statement.qualifiers[:number]
        ]
        new = statement.model_copy(update={"qualifiers": qualifiers, "id": statement.id if qualifiers else ""})
        content = _content(new)
        if not qualifiers:
            if content in plain:
                continue
            plain.add(content)
        elif not new.id:
            same = known.get(content)
            new.id = same.pop(0) if same else f"urn:uuid:{uuid.uuid4()}"
        result.append(new)
    return result


def _content(statement: Statement) -> str:
    """What the statement says, to compare it with others."""
    return statement.model_dump_json(exclude={"id"})


def problem_of_statements(statements: Sequence[Statement], library: str, key: str) -> str | None:
    """Why an item cannot have these statements, or None.

    Args:
        statements: All statements of the item
        library: ID of its library
        key: Its key
    """
    ids = [statement.id for statement in statements if statement.id]
    if len(set(ids)) < len(ids):
        return "Two relations have the same ID"
    itself = (key, f"{library}/{key}")
    if any(not each.subject and each.kind is ObjectKind.ITEM and each.object in itself for each in statements):
        return "An item cannot be related to itself"
    if any(entry.predicate in RESERVED for each in statements for entry in (each, *each.qualifiers)):
        return "Only Bibliograph itself notes who has created or changed an item"
    return None


def iri_node(iri: str) -> NamedNode:
    """An address for a triple. Characters that are not allowed there are encoded."""
    for safe in ("/?#@!$&()*+,;=:~%", "/?#@!$&()*+,;=:~"):
        try:
            return NamedNode(iri)
        except ValueError:
            scheme, _, rest = iri.partition(":")
            iri = f"{scheme}:{quote(rest, safe=safe)}"
    return NamedNode(iri)


def write_ntriples(statement: Statement, item: str, address: Callable[[str], str]) -> list[str]:
    """The lines for one statement.

    Args:
        statement: The statement. It has an ID if it has qualifiers
        item: Address of the item that it belongs to
        address: Returns the address of an item that is given as `key` or `library/key`
    """

    def node(entry: Qualifier) -> NamedNode | Literal:
        if entry.kind is ObjectKind.TEXT:
            if entry.language:
                return Literal(entry.object, language=entry.language)
            return Literal(entry.object, datatype=iri_node(entry.datatype)) if entry.datatype else Literal(entry.object)
        return iri_node(address(entry.object) if entry.kind is ObjectKind.ITEM else entry.object)

    triple = Triple(iri_node(statement.subject or item), iri_node(statement.predicate), node(statement))
    lines = [triple]
    if statement.qualifiers:
        name = iri_node(statement.id)
        lines.append(Triple(name, REIFIES, triple))
        lines += [Triple(name, iri_node(each.predicate), node(each)) for each in statement.qualifiers]
    return [f"{line} ." for line in lines]


def parse_line(line: str) -> Triple | None:
    """The triple in a line of N-Triples, or None if there is something else. Nodes without an address do not count."""
    try:
        found = [quad.triple for quad in parse(line, RdfFormat.N_TRIPLES)]
    except SyntaxError:
        return None
    if len(found) != 1 or not isinstance(found[0].subject, NamedNode):
        return None
    value = found[0].object
    if isinstance(value, Triple):
        is_known = found[0].predicate == REIFIES and _is_simple(value)
        return found[0] if is_known else None
    return found[0] if isinstance(value, NamedNode | Literal) else None


@dataclass
class ReadStatements:
    """The statements in a text."""

    statements: list[Statement]
    unknown: list[str]
    """Lines that are something else. Keep them when you write the text again"""


def read_ntriples(
    lines: Iterable[str], itself: Callable[[str], bool], item_at: Callable[[str], str | None]
) -> ReadStatements:
    """The statements in lines of N-Triples, in their order.

    Args:
        lines: The text. Empty lines and comments are left out
        itself: Whether an address stands for the item that the statements belong to
        item_at: Returns the item with an address, as `key` or `library/key`, or None if it is not that of an item
    """
    unknown: list[str] = []
    plain: dict[Triple, list[str]] = {}
    named: dict[NamedNode, tuple[Triple, list[str]]] = {}
    others: list[tuple[Triple, str]] = []
    for line in dict.fromkeys(line.strip() for line in lines):
        if not line or line.startswith("#"):
            continue
        triple = parse_line(line)
        if triple is None:
            unknown.append(line)
        elif isinstance(triple.object, Triple):
            assert isinstance(triple.subject, NamedNode)
            if triple.subject in named:
                unknown.append(line)
            else:
                named[triple.subject] = (triple.object, [line])
        else:
            others.append((triple, line))
    qualifiers: dict[NamedNode, list[Triple]] = {name: [] for name in named}
    for triple, line in others:
        if isinstance(triple.subject, NamedNode) and triple.subject in named:
            qualifiers[triple.subject].append(triple)
            named[triple.subject][1].append(line)
        else:
            plain.setdefault(triple, []).append(line)
    by_triple: dict[Triple, list[NamedNode]] = {triple: [] for triple in plain}
    for name, (triple, _) in named.items():
        by_triple.setdefault(triple, []).append(name)

    statements = []
    for triple, names in by_triple.items():
        described: list[NamedNode | None] = [name for name in names if qualifiers[name]]
        for about in described or [None]:
            subject = str(triple.subject.value) if isinstance(triple.subject, NamedNode) else ""
            try:
                statements.append(
                    Statement.model_validate(
                        {
                            "id": about.value if about else "",
                            "subject": "" if itself(subject) else subject,
                            "qualifiers": [_stated(each, item_at) for each in qualifiers[about]] if about else [],
                            **_stated(triple, item_at),
                        }
                    )
                )
            except ValidationError:
                unknown += plain.get(triple, []) + (named[about][1] if about else [])
    return ReadStatements(statements, list(dict.fromkeys(unknown)))


def _is_simple(triple: Triple) -> bool:
    return isinstance(triple.subject, NamedNode) and isinstance(triple.object, NamedNode | Literal)


def _stated(triple: Triple, item_at: Callable[[str], str | None]) -> dict[str, str]:
    """Predicate and object."""
    value, predicate = triple.object, triple.predicate.value
    if isinstance(value, NamedNode):
        item = item_at(value.value)
        kind = ObjectKind.ITEM if item else ObjectKind.IRI
        return {"predicate": predicate, "kind": kind, "object": item or value.value}
    assert isinstance(value, Literal)
    datatype = "" if value.language or value.datatype.value == _STRING else value.datatype.value
    return {
        "predicate": predicate,
        "kind": ObjectKind.TEXT,
        "object": value.value,
        "datatype": datatype,
        "language": value.language or "",
    }
