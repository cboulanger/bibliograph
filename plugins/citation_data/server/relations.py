"""Citations as relations of items."""

from collections.abc import Iterable, Sequence

from bibliograph.plugin_api import Item, ObjectKind, Qualifier, Statement

CITO = "http://purl.org/spar/cito/"
CITES = f"{CITO}cites"
SOURCE = "http://purl.org/dc/elements/1.1/source"
"""The detail "source" of the plugin `relations`"""


def is_citation(statement: Statement) -> bool:
    """Whether a statement says that the item cites something. In CiTO, `critiques` and all the others are citations too."""
    name = statement.predicate.removeprefix(CITO)
    # Terms for the opposite direction are `isCitedBy`, `isCritiquedBy` and so on
    is_term = name != statement.predicate and not (name.startswith("is") and "By" in name)
    return is_term and not statement.subject and statement.kind is not ObjectKind.TEXT


def cites(item: Item, objects: Iterable[str]) -> bool:
    """Whether an item has a relation that it cites one of these keys or addresses."""
    wanted = set(objects)
    return any(is_citation(each) and each.object in wanted for each in item.statements)


def add_citation(statements: Sequence[Statement], key: str, addresses: Sequence[str], source: str) -> list[Statement]:
    """The statements of an item together with a citation.

    If the item cites the address of the publication already, and the publication is in the library now, the relation leads to
    its item from now on. Everything else that it says stays.

    Args:
        statements: Those that the item has
        key: The item that is cited. Empty if it is not in the library
        addresses: All addresses of the publication, the best one first
        source: Address of the evidence
    """
    if any(is_citation(each) and each.object in {key, *(addresses if not key else ())} for each in statements):
        return list(statements)
    if key:
        moved = [
            each.model_copy(update={"kind": ObjectKind.ITEM, "object": key})
            if is_citation(each) and each.object in addresses
            else each
            for each in statements
        ]
        if moved != list(statements):
            return moved
    target = (ObjectKind.ITEM, key) if key else (ObjectKind.IRI, addresses[0])
    evidence = Qualifier(predicate=SOURCE, kind=ObjectKind.IRI, object=source)
    return [*statements, Statement(predicate=CITES, kind=target[0], object=target[1], qualifiers=[evidence])]
