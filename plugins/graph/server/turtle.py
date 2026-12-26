"""Writes Turtle that people can read: grouped, with short forms, and in the order of the facts.

Oxigraph can write Turtle too, but keeps neither the order nor the short form of qualifiers.
"""

import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping

from pyoxigraph import BlankNode, Literal, NamedNode

from .facts import Fact, Node, Term, rdf

_LOCAL = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
"""The names that are safe after a prefix without escaping"""


class _Writer:
    def __init__(self, facts: Iterable[Fact], prefixes: Mapping[str, str], relative: Callable[[str], str | None]):
        self._prefixes = sorted(prefixes.items(), key=lambda entry: -len(entry[1]))
        self._relative = relative
        self._used: set[str] = set()
        self._groups: dict[Node, dict[NamedNode, list[Fact]]] = {}
        counted: Counter[Term] = Counter()
        for fact in dict.fromkeys(facts):
            self._groups.setdefault(fact.subject, {}).setdefault(fact.predicate, []).append(fact)
            counted.update(fact.object if isinstance(fact.object, tuple) else [fact.object])
            counted.update(value for _, value in fact.qualifiers)
        # An unnamed node that is mentioned once is written where it is mentioned
        self._inline = {node for node in self._groups if isinstance(node, BlankNode) and counted[node] == 1}

    def write(self) -> str:
        blocks = [
            f"{self._term(subject)}{self._about(subject, '    ')} ."
            for subject in self._groups
            if subject not in self._inline
        ]
        used = {prefix: namespace for prefix, namespace in self._prefixes if prefix in self._used}
        head = "".join(f"@prefix {prefix}: <{used[prefix]}> .\n" for prefix in sorted(used))
        return "\n".join(part for part in (head, "\n\n".join(blocks) + "\n" if blocks else "") if part)

    def _about(self, subject: Node, indent: str) -> str:
        parts = []
        for predicate, facts in self._groups[subject].items():
            name = "a" if predicate == rdf("type") else self._term(predicate)
            objects = f",\n{indent}    ".join(self._object(fact, indent) for fact in facts)
            parts.append(f"{name} {objects}")
        separator = f" ;\n{indent}"
        return f"\n{indent}{separator.join(parts)}"

    def _object(self, fact: Fact, indent: str) -> str:
        if isinstance(fact.object, tuple):
            return f"( {' '.join(self._term(value) for value in fact.object)} )"
        text = self._nested(fact.object, indent)
        if not fact.qualifiers:
            return text
        said = " ; ".join(f"{self._term(name)} {self._term(value)}" for name, value in fact.qualifiers)
        name = f"~ {self._term(fact.id)}" if fact.id else ""
        return f"{text} {name}\n{indent}        {{| {said} |}}"

    def _nested(self, term: Term, indent: str) -> str:
        if isinstance(term, BlankNode) and term in self._inline:
            return f"[{self._about(term, indent + '    ')}\n{indent}]"
        return self._term(term)

    def _term(self, term: Term) -> str:
        if isinstance(term, NamedNode):
            return self._iri(term.value)
        if isinstance(term, Literal):
            plain = str(Literal(term.value))
            if term.language:
                return f"{plain}@{term.language}"
            datatype = term.datatype.value
            is_text = datatype == "http://www.w3.org/2001/XMLSchema#string"
            return plain if is_text else f"{plain}^^{self._iri(datatype)}"
        return str(term)

    def _iri(self, iri: str) -> str:
        relative = self._relative(iri)
        if relative is not None:
            return f"<{relative}>"
        for prefix, namespace in self._prefixes:
            if iri.startswith(namespace) and _LOCAL.fullmatch(iri, len(namespace)):
                self._used.add(prefix)
                return f"{prefix}:{iri[len(namespace) :]}"
        return str(NamedNode(iri))


def write_turtle(
    facts: Iterable[Fact], prefixes: Mapping[str, str], relative: Callable[[str], str | None] = lambda _: None
) -> str:
    """The facts as Turtle.

    Qualifiers have the form of RDF 1.2. Use `without_qualifiers` before for programs that do not know it.

    Args:
        facts: What to write
        prefixes: Namespaces by their prefixes. Only those that are needed are written
        relative: The address in relation to the document, or None if it has to be complete
    """
    return _Writer(facts, prefixes, relative).write()
