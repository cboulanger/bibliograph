"""The libraries of a user, opened when they are needed, and items by their place in them."""

from collections.abc import Iterable, Iterator
from typing import NamedTuple

from bibliograph.access import LibraryAccess, Right, User
from bibliograph.errors import NotFound
from bibliograph.library_api import Item, LibraryContent, LibraryStore, ObjectKind, Statement, sort_text
from bibliograph.linked_items import LinkedItems, Target

SAME_AS = "http://www.w3.org/2002/07/owl#sameAs"
DIFFERENT_FROM = "http://www.w3.org/2002/07/owl#differentFrom"
REPLACES = "http://purl.org/dc/terms/replaces"
"""Tells which items were merged into one. The plugin `zotero` writes it so that Zotero understands it"""


class Place(NamedTuple):
    """Where an item is."""

    library: str
    key: str

    @classmethod
    def of(cls, value: str, library: str) -> "Place":
        """The place that the object of a statement names.

        Args:
            value: A key, or `library/key`
            library: Where the item with the statement is
        """
        own, _, key = value.rpartition("/")
        return cls(own or library, key)

    def seen_from(self, library: str) -> str:
        """The object of a statement of an item in this library."""
        return self.key if library == self.library else f"{self.library}/{self.key}"


def related(statements: Iterable[Statement], library: str, predicate: str) -> set[Place]:
    """The items to which a relation in the statements of an item leads."""
    return {
        Place.of(each.object, library)
        for each in statements
        # A statement with a subject is about something else
        if each.predicate == predicate and each.kind is ObjectKind.ITEM and not each.subject
    }


def relation(predicate: str, other: Place, library: str) -> Statement:
    """The statement of an item in a library that relates it to another item."""
    return Statement(predicate=predicate, kind=ObjectKind.ITEM, object=other.seen_from(library))


class UserLibraries:
    """What a user can open."""

    def __init__(self, store: LibraryStore, accesses: Iterable[LibraryAccess], user: User):
        self._store = store
        self._user = user
        self._accesses = {access.id: access for access in accesses}
        self._opened: dict[str, LinkedItems] = {}
        self._silent: set[str] = set()

    def __iter__(self) -> Iterator[str]:
        return iter(self._accesses)

    def __contains__(self, library: str) -> bool:
        return library in self._accesses

    def name(self, library: str) -> str:
        """Name of a library."""
        return self._accesses[library].name

    def open(self, library: str) -> LibraryContent:
        """The content of a library.

        Raises:
            NotFound: If the user cannot open it, or if it does not exist
        """
        return self._linked(library).content

    def describe(self, library: str, item: Item) -> Target:
        """What users see of an item, always with the name of its library."""
        return self._linked(library).item(item).model_copy(update={"library_name": self.name(library)})

    def can_edit(self, library: str) -> bool:
        """Whether the user can change the items of a library."""
        return self._accesses[library].right >= Right.EDIT and self.open(library).can_edit()

    def can_relate(self, library: str) -> bool:
        """Whether the user can add relations to the items of a library."""
        return self.can_edit(library) and self.open(library).schema.statements

    def read(self, place: Place) -> Item:
        """An item.

        Raises:
            NotFound: If it does not exist, or if the user cannot open its library
        """
        found = self.open(place.library).get([place.key])
        if not found:
            raise NotFound("This item does not exist any more")
        return found[0]

    def is_silent(self, library: str) -> bool:
        """Whether a library did not answer. It is not asked again."""
        return library in self._silent

    def give_up(self, library: str) -> None:
        """Note that a library does not answer."""
        self._silent.add(library)

    def silent_names(self) -> list[str]:
        """The names of the libraries that did not answer."""
        return self.sorted_names(self._silent)

    def sorted_names(self, libraries: Iterable[str]) -> list[str]:
        """The names of libraries for a list."""
        return sorted((self.name(each) for each in libraries), key=sort_text)

    def _linked(self, library: str) -> LinkedItems:
        if library not in self._accesses:
            raise NotFound("There is no such library")
        if library not in self._opened:
            self._opened[library] = LinkedItems(self._store, self._accesses.values(), self._user, library)
        return self._opened[library]
