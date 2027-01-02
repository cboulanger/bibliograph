"""The people who have created and changed items, as private triples. Nobody has entered them, and nothing exports them."""

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass

from bibliograph.plugin_api import (
    CREATED_BY,
    MODIFIED_BY,
    Contribution,
    KnownPerson,
    ObjectKind,
    PeopleFacts,
    PluginContext,
    Statement,
)
from pyoxigraph import BlankNode, Literal, NamedNode

from .addresses import node
from .describe import DCTERMS, FOAF, XSD, literal
from .facts import Fact, rdf

WITHOUT_BASE = "urn:x-bibliograph:user:"
"""For users without an address of their own, as long as the installation has no base address"""


@dataclass(frozen=True)
class Person:
    """Somebody in the graph."""

    address: str
    name: str


@dataclass(frozen=True)
class KnownPeople:
    """Everybody who is mentioned in a library, and what plugins say about them."""

    people: Mapping[str, Person]
    """By the ID in contributions"""
    facts: Sequence[Statement] = ()


class Directory:
    """Finds the addresses of people. They are not stored, because a user can connect an account or rename it."""

    def __init__(self, context: PluginContext, base: str):
        """
        Args:
            context: The context of the plugin
            base: The base address of the installation, without a slash at the end, or empty
        """
        self._context = context
        self._base = base

    def look_up(self, people: Mapping[str, KnownPerson]) -> KnownPeople:
        """What is known about people at present, see `recorded_people`."""
        if not people:
            return KnownPeople({})
        known = self._context.describe_people(people)
        found = {person: Person(self._address(person, each), each.name) for person, each in known.items()}
        users = {each.user: found[person].address for person, each in known.items() if each.user}
        facts = [fact for plugin in self._context.services(PeopleFacts) for fact in plugin.facts(users)]
        return KnownPeople(found, facts)

    def _address(self, person: str, known: KnownPerson) -> str:
        name = known.user or person
        return known.address or (f"{self._base}/#user:{name}" if self._base else f"{WITHOUT_BASE}{name}")


def describe_contributions(
    item: NamedNode, found: Iterable[Contribution], people: Mapping[str, Person], name: str
) -> Iterator[Fact]:
    """Who has created and changed an item.

    Args:
        item: The node of the item
        found: With the latest change first
        people: Those who are in it
        name: Beginning of the names for nodes without an address
    """
    present: set[tuple[str, str]] = set()
    for each in found:
        address = people[each.person].address
        if (each.action, address) in present:
            continue  # The same user with another ID, and an earlier change
        present.add((each.action, address))
        predicate = CREATED_BY if each.action == "created" else MODIFIED_BY
        time = Literal(each.time, datatype=NamedNode(f"{XSD}dateTime"))
        said = ((NamedNode(f"{DCTERMS}date"), time),) if each.time else ()
        about = BlankNode(f"{name}.{len(present)}") if said else None
        yield Fact(item, node(predicate), node(address), about, said)


def describe_accounts(known: KnownPeople, chosen: Callable[[str], str]) -> Iterator[Fact]:
    """The nodes of people, and what plugins say about them.

    The nodes stand for accounts, because the same person can be the author of an item too.

    Args:
        known: What to describe
        chosen: The address that stands for an entry of an authority file, if there are several
    """
    for person in known.people.values():
        account = node(person.address)
        yield Fact(account, rdf("type"), NamedNode(f"{FOAF}OnlineAccount"))
        if person.name:
            yield Fact(account, NamedNode(f"{FOAF}name"), Literal(person.name))
    for stated in known.facts:
        if stated.subject and stated.kind is not ObjectKind.ITEM:
            value = node(chosen(stated.object)) if stated.kind is ObjectKind.IRI else literal(stated)
            yield Fact(node(chosen(stated.subject)), node(stated.predicate), value)
