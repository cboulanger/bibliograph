"""Statements that never leave Bibliograph, because their predicate is private.

Everything that gives statements to others asks here: exports, archives, copies, other systems and public libraries.
"""

from collections.abc import Collection, Iterable, Sequence

from bibliograph.library_api import Item, ObjectKind, Statement, Vocabularies

NAMESPACE = "https://bibliograph.org/ns/"
"""Of the predicates that no ontology has"""
CREATED_BY = f"{NAMESPACE}createdBy"
"""Leads from an item to the user who has created it. `dcterms:creator` is the author of the publication"""
MODIFIED_BY = f"{NAMESPACE}modifiedBy"
"""Leads from an item to a user who has changed it"""
RESERVED = frozenset({CREATED_BY, MODIFIED_BY})
"""Only the server says these, so nobody can enter them"""


class PrivatePredicates:
    """Separates private statements from the others."""

    def __init__(self, predicates: Iterable[str] = ()):
        """
        Args:
            predicates: The addresses of those that are private besides `RESERVED`
        """
        self.all = RESERVED | frozenset(predicates)

    def __contains__(self, predicate: str) -> bool:
        return predicate in self.all

    def public(self, statements: Iterable[Statement]) -> list[Statement]:
        """What others may see of statements. Details of a relation can be private too."""
        return [self._public(each) for each in statements if each.predicate not in self.all]

    def _public(self, statement: Statement) -> Statement:
        qualifiers = [each for each in statement.qualifiers if each.predicate not in self.all]
        if len(qualifiers) == len(statement.qualifiers):
            return statement
        return statement.model_copy(update={"qualifiers": qualifiers, "id": statement.id if qualifiers else ""})

    def hide(self, items: Iterable[Item]) -> list[Item]:
        """Items as others may see them."""
        return [item.model_copy(update={"statements": self.public(item.statements)}) for item in items]

    def restore(self, statements: Sequence[Statement], known: Iterable[Statement]) -> list[Statement]:
        """Add the private parts to statements that come back from another system, which has not received them.

        Args:
            statements: What the other system says
            known: What the item has here
        """
        by_id: dict[str, Statement] = {}
        plain: dict[str, list[Statement]] = {}
        private: list[Statement] = []
        for each in known:
            if each.predicate in self.all:
                private.append(each)
                continue
            shown = self._public(each)
            if shown is not each:
                if shown.id:
                    by_id[shown.id] = each
                else:
                    plain.setdefault(shown.model_dump_json(), []).append(each)
        result: list[Statement] = []
        for each in statements:
            if each.id in by_id:
                own = [one for one in by_id[each.id].qualifiers if one.predicate in self.all]
                missing = [one for one in own if one not in each.qualifiers]
                result.append(each.model_copy(update={"qualifiers": [*each.qualifiers, *missing]}))
            else:
                result += plain.get(each.model_dump_json(), [each])
        present = {each.id or each.model_dump_json() for each in result}
        return result + [each for each in private if (each.id or each.model_dump_json()) not in present]


def private_predicates(vocabularies: Iterable[Vocabularies]) -> PrivatePredicates:
    """All predicates that are private here.

    Args:
        vocabularies: Those of all plugins
    """
    return PrivatePredicates(predicate for each in vocabularies for predicate in each.private_predicates())


def mentions(statement: Statement, objects: Collection[str]) -> bool:
    """Whether a statement leads to one of these objects."""
    return statement.kind is not ObjectKind.TEXT and statement.object in objects
