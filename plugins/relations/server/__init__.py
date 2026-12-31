"""What the page "Relations" of the editor needs: vocabularies, and what is at the other end of a relation.

The statements themselves are part of the items, see `Statement` in the plugin API.
"""

from collections import Counter
from collections.abc import Sequence
from typing import Annotated

from bibliograph.plugin_api import (
    Authorities,
    CurrentUser,
    Incoming,
    ItemQuery,
    LibraryContent,
    LibraryStore,
    LinkedItems,
    NotFound,
    ObjectKind,
    Permission,
    SortKey,
    Statement,
    Target,
    User,
    Vocabularies,
    Vocabulary,
    get,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from fastapi import Query
from pydantic import BaseModel

from .vocabularies import DIFFERENT_FROM, RELATED, SAME_AS, VOCABULARIES

FOUND = 20


class Links(BaseModel):
    """What the statements of an item point to, and what points to it."""

    items: dict[str, Target]
    """By the object of the statement"""
    names: dict[str, str]
    """What authority files and the library know about IRIs"""
    incoming: list[Incoming]
    closed: dict[str, int]
    """How many relations of the kinds that were left out lead to the item, by predicate"""


class Plugin(BasePlugin, Vocabularies):
    """The server side of the plugin."""

    @provides(Vocabularies)
    def own_vocabularies(self) -> Vocabularies:
        """Other plugins can use the predicates too."""
        return self

    def vocabularies(self) -> Sequence[Vocabulary]:
        """Those that every installation offers."""
        return VOCABULARIES

    @get("/vocabularies", Permission.VISIT)
    def list_vocabularies(self) -> list[Vocabulary]:
        """The predicates that are offered."""
        services = [plugin for plugin in self.context.services(Vocabularies) if plugin is not self]
        others = [each for plugin in services for each in plugin.vocabularies()]
        offered: set[str] = set()
        result = []
        for vocabulary in [*VOCABULARIES, *others]:
            terms = [term for term in vocabulary.terms if term.iri not in offered]
            offered.update(term.iri for term in terms)
            result.append(vocabulary.model_copy(update={"terms": terms}))
        return result

    @get("/libraries/{library}/items/{key}/links", Permission.VISIT)
    def describe_links(
        self,
        library: str,
        key: str,
        user: CurrentUser,
        closed: Annotated[list[str], Query(max_length=100)] = [],  # noqa: B006
    ) -> Links:
        """What is at the other end of the relations of an item.

        Args:
            library: ID of the library
            key: Key of the item
            user: The one who asks
            closed: Predicates of which only the number is wanted, because the page does not show the single relations
        """
        linked = self._linked(library, user)
        items = linked.content.get([key])
        if not items:
            raise NotFound("This item does not exist any more")
        # Zotero notes at both ends that two items are related. That is one relation
        mutual = {
            (each.object if "/" in each.object else f"{library}/{each.object}")
            for each in items[0].statements
            if is_mutual(each)
        }
        incoming = [
            each
            for each in linked.incoming(key)
            if not (is_mutual(each.statement) and f"{each.source.library}/{each.source.key}" in mutual)
        ]
        numbers = Counter(each.statement.predicate for each in incoming if each.statement.predicate in closed)
        incoming = [each for each in incoming if each.statement.predicate not in closed]
        shown = [each for each in items[0].statements if each.predicate not in closed]
        # Those of qualifiers too, and IRIs that are subjects
        entries = [entry for each in shown for entry in (each, *each.qualifiers)]
        iris = {entry.object for entry in entries if entry.kind is ObjectKind.IRI}
        iris |= {each.subject for each in [*shown, *(each.statement for each in incoming)] if each.subject}
        return Links(
            items=linked.targets({entry.object for entry in entries if entry.kind is ObjectKind.ITEM}),
            names=self._names(linked.content, iris),
            incoming=incoming,
            closed=dict(numbers),
        )

    @get("/libraries/{library}/found", Permission.VIEW)
    def find_items(
        self,
        library: str,
        user: CurrentUser,
        text: Annotated[str, Query(max_length=1000)] = "",
        keys: Annotated[list[str], Query(max_length=100)] = [],  # noqa: B006
    ) -> list[Target]:
        """Items to choose from: those with these keys, or else what a search finds. Without a text, those that were changed last."""
        linked = self._linked(library, user)
        if keys:
            return [linked.item(item) for item in linked.content.get(keys)]
        sort = SortKey.CREATORS if text.strip() else SortKey.MODIFIED
        query = ItemQuery(search=text, sort=sort, descending=sort is SortKey.MODIFIED, limit=FOUND)
        return [linked.row(row) for row in linked.content.find(query).items]

    def _linked(self, library: str, user: User) -> LinkedItems:
        libraries = self.context.access.libraries(user, public=True)
        return LinkedItems(self.context.service(LibraryStore), libraries, user, library)

    def _names(self, content: LibraryContent, iris: set[str]) -> dict[str, str]:
        if not iris:
            return {}
        names = {
            iri: entity.name
            for authorities in self.context.services(Authorities)
            for iri, entity in authorities.names(iris).items()
        }
        return names | {entity.pid: entity.name for entity in content.entities() if entity.pid in iris}


def is_mutual(statement: Statement) -> bool:
    """Whether a statement says the same at both ends, and nothing more."""
    is_related = statement.predicate in (RELATED, SAME_AS, DIFFERENT_FROM) and statement.kind is ObjectKind.ITEM
    return is_related and not statement.subject and not statement.qualifiers
