"""Reads vocabularies from ontologies in Turtle, which administrators paste into the settings."""

from collections.abc import Iterator

from bibliograph.plugin_api import InvalidRequest, ObjectKind, Vocabulary
from bibliograph.plugin_api import Term as VocabularyTerm
from pydantic import ValidationError
from pyoxigraph import Literal, NamedNode, RdfFormat, Triple, parse

from .describe import PREFIXES

RDFS = PREFIXES["rdfs"]
OWL = PREFIXES["owl"]
_PROPERTIES = {
    PREFIXES["rdf"] + "Property",
    *(OWL + name for name in ("ObjectProperty", "DatatypeProperty", "AnnotationProperty")),
}
_BASIC = {PREFIXES[prefix] for prefix in ("rdf", "rdfs", "owl", "xsd")}


def read_vocabularies(text: str) -> list[Vocabulary]:
    """One vocabulary for each prefix, with the properties in its namespace.

    A line such as `@prefix foaf: <http://xmlns.com/foaf/0.1/> .` is enough to use the short form.

    Raises:
        InvalidRequest: If the text is not Turtle
    """
    if not text.strip():
        return []
    try:
        reader = parse(text, RdfFormat.TURTLE)
        triples = [quad.triple for quad in reader]
        prefixes = reader.prefixes
    except (SyntaxError, ValueError) as error:
        place = f"Line {error.lineno}: " if isinstance(error, SyntaxError) and error.lineno else ""
        raise InvalidRequest(f"The vocabularies are not valid Turtle. {place}{error}") from error
    properties = _properties(triples)
    vocabularies = []
    for prefix, namespace in prefixes.items():
        if not prefix or namespace in _BASIC:
            continue
        # The longest namespace is the right one, if one is a part of another
        others = [each for each in prefixes.values() if len(each) > len(namespace) and each.startswith(namespace)]
        terms = [
            term
            for term in properties
            if term.iri.startswith(namespace) and not any(term.iri.startswith(other) for other in others)
        ]
        try:
            vocabularies.append(Vocabulary(prefix=prefix, namespace=namespace, label=prefix, terms=terms))
        except ValidationError as error:
            raise InvalidRequest(f"'{namespace}' is not a full address") from error
    return vocabularies


def _properties(triples: list[Triple]) -> list[VocabularyTerm]:
    kinds: dict[str, ObjectKind] = {}
    labels: dict[str, dict[str, str]] = {}
    inverse: dict[str, str] = {}
    for triple in triples:
        if not isinstance(triple.subject, NamedNode):
            continue
        subject = triple.subject.value
        predicate = triple.predicate.value
        value = triple.object
        if predicate == PREFIXES["rdf"] + "type" and isinstance(value, NamedNode) and value.value in _PROPERTIES:
            is_text = value.value == OWL + "DatatypeProperty"
            if is_text or subject not in kinds:
                kinds[subject] = ObjectKind.TEXT if is_text else ObjectKind.IRI
        elif predicate == RDFS + "label" and isinstance(value, Literal):
            language = (value.language or "en").partition("-")[0]
            labels.setdefault(subject, {}).setdefault(language, value.value)
        elif predicate == OWL + "inverseOf" and isinstance(value, NamedNode):
            inverse.setdefault(subject, value.value)
            inverse.setdefault(value.value, subject)

    def names(iri: str) -> dict[str, str]:
        found = labels.get(iri, {})
        fallback = next(iter(found.values()), iri.rstrip("/").replace("#", "/").rpartition("/")[2])
        return {"en": fallback, **found}

    def read() -> Iterator[VocabularyTerm]:
        for iri, kind in kinds.items():
            opposite = names(inverse[iri]) if iri in inverse else {}
            try:
                yield VocabularyTerm(iri=iri, labels=names(iri), inverse=opposite, expects=kind)
            except ValidationError:
                continue  # Its address could not be used in a relation either

    return list(read())
