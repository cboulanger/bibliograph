"""The relations of one item as Turtle that users can edit.

Items appear with relative addresses: `<>` is the item itself, `<KEY>` another one in the same library, and `</library/KEY>`
one in another library. The text is therefore independent of the base address.
"""

from collections.abc import Iterable, Mapping, Sequence

from bibliograph.plugin_api import RESERVED, InvalidRequest, Item, ObjectKind, Qualifier, Statement
from pydantic import ValidationError
from pyoxigraph import BlankNode, Literal, NamedNode, RdfFormat, Triple, parse

from .addresses import LOCAL, Addresses, item_at
from .describe import PREFIXES, relations
from .facts import rdf
from .turtle import write_turtle

STRING = PREFIXES["xsd"] + "string"


def write_relations(item: Item, library: str, prefixes: Mapping[str, str]) -> str:
    """The statements of an item."""
    own = f"{LOCAL}{library}/"

    def relative(iri: str) -> str | None:
        if iri == own + item.key:
            return ""
        if iri.startswith(own):
            return iri[len(own) :]
        return f"/{iri[len(LOCAL) :]}" if iri.startswith(LOCAL) else None

    return write_turtle(relations(item, Addresses(library, LOCAL)), prefixes, relative)


def read_relations(
    text: str, key: str, library: str, prefixes: Mapping[str, str], addresses: Mapping[str, str | None]
) -> list[Statement]:
    """The statements in a text.

    Args:
        text: Turtle
        key: The item that `<>` stands for
        library: ID of its library
        prefixes: Short forms that need not be declared
        addresses: What the addresses of items begin with, see `item_at`

    Raises:
        InvalidRequest: If the text is not valid, or contains something that cannot be stored
    """
    return _Reader(key, library, {LOCAL: None, **addresses}).read(_parse(text, f"{LOCAL}{library}/{key}", prefixes))


def _parse(text: str, base: str, prefixes: Mapping[str, str]) -> list[Triple]:
    head = " ".join(f"@prefix {prefix}: <{namespace}> ." for prefix, namespace in prefixes.items())
    try:
        return [quad.triple for quad in parse(f"{head}\n{text}", RdfFormat.TURTLE, base_iri=base)]
    except SyntaxError as error:
        message = (error.msg or "This is not valid Turtle").partition(" at line ")
        reason = message[2].partition(": ")[2] or message[0]
        raise InvalidRequest(f"Line {max(1, (error.lineno or 2) - 1)}: {_shortened(reason)}") from error


def _shortened(message: str) -> str:
    """The parser repeats the line, whose number is not that of the user."""
    return message.rpartition(" (line ")[0] or message


def _checked[T: Qualifier](model: type[T], triple: Triple, values: Mapping[str, object]) -> T:
    try:
        return model.model_validate(values)
    except ValidationError as error:
        raise InvalidRequest(f"{_shown(triple)}: {error.errors()[0]['msg'].removeprefix('Value error, ')}") from error


def _shown(triple: Triple) -> str:
    """A triple in a message, with the addresses of items as users write them."""
    return str(triple).replace(f"<{LOCAL}", "</")


class _Reader:
    def __init__(self, key: str, library: str, addresses: Mapping[str, str | None]):
        self._key = key
        self._library = library
        self._addresses = addresses

    def read(self, triples: Sequence[Triple]) -> list[Statement]:
        reified: dict[NamedNode | BlankNode, Triple] = {}
        for triple in triples:
            if triple.predicate == rdf("reifies"):
                if not isinstance(triple.object, Triple) or isinstance(triple.subject, Triple):
                    raise InvalidRequest("'rdf:reifies' needs a triple as its object")
                if triple.subject in reified:
                    raise InvalidRequest(f"{triple.subject} stands for several statements")
                reified[triple.subject] = triple.object
        qualifiers: dict[NamedNode | BlankNode, list[Qualifier]] = {name: [] for name in reified}
        plain: dict[Triple, None] = {}
        for triple in triples:
            if triple.predicate == rdf("reifies"):
                continue
            if not isinstance(triple.subject, Triple) and triple.subject in reified:
                qualifiers[triple.subject].append(_checked(Qualifier, triple, self._stated(triple)))
            else:
                plain[triple] = None
        for triple in reified.values():
            if triple not in plain:
                raise InvalidRequest(f"Something is said about a statement that is not in the text: {_shown(triple)}")
        return list(self._statements(plain, reified, qualifiers))

    def _statements(
        self,
        plain: Iterable[Triple],
        reified: Mapping[NamedNode | BlankNode, Triple],
        qualifiers: Mapping[NamedNode | BlankNode, list[Qualifier]],
    ) -> Iterable[Statement]:
        names: dict[Triple, list[NamedNode | BlankNode]] = {}
        for name, triple in reified.items():
            if qualifiers[name]:
                names.setdefault(triple, []).append(name)
        for triple in plain:
            stated = self._stated(triple)
            subject = self._subject(triple)
            described: Sequence[NamedNode | BlankNode | None] = names.get(triple) or [None]
            for about in described:
                yield _checked(
                    Statement,
                    triple,
                    {
                        "subject": subject,
                        "id": about.value if isinstance(about, NamedNode) else "",
                        "qualifiers": qualifiers[about] if about else [],
                        **stated,
                    },
                )

    def _subject(self, triple: Triple) -> str:
        subject = triple.subject
        if not isinstance(subject, NamedNode):
            raise InvalidRequest(
                f"Nodes without an address cannot be stored, only items, addresses and texts: {_shown(triple)}"
            )
        item = item_at(subject.value, self._library, self._addresses)
        if item == self._key:
            return ""
        if subject.value.startswith(LOCAL):
            raise InvalidRequest(f"Relations of another item belong to that item: {item or subject.value}")
        return subject.value

    def _stated(self, triple: Triple) -> dict[str, str]:
        """Predicate and object."""
        predicate = triple.predicate.value
        if predicate.startswith(LOCAL):
            name = predicate.rpartition("/")[2]
            raise InvalidRequest(f"The predicate '{name}' needs a prefix or a full address, such as cito:cites")
        if predicate in RESERVED:
            raise InvalidRequest(f"Only Bibliograph itself notes this: {_shown(triple)}")
        value = triple.object
        stated: dict[str, str] = {"predicate": predicate}
        if isinstance(value, NamedNode):
            item = item_at(value.value, self._library, self._addresses)
            if item is None and value.value.startswith(LOCAL):
                raise InvalidRequest(f"This is not the address of an item: {value.value.removeprefix(LOCAL)}")
            stated |= (
                {"kind": ObjectKind.ITEM, "object": item} if item else {"kind": ObjectKind.IRI, "object": value.value}
            )
        elif isinstance(value, Literal):
            datatype = value.datatype.value
            is_typed = not value.language and datatype != STRING
            stated |= {
                "kind": ObjectKind.TEXT,
                "object": value.value,
                "language": value.language or "",
                "datatype": datatype if is_typed else "",
            }
        else:
            raise InvalidRequest(
                f"Nodes without an address cannot be stored, only items, addresses and texts: {_shown(triple)}"
            )
        return stated
