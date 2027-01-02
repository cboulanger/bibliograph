"""The people who have created and changed items: who they are, and what plugins know about them.

A person is a text: the ID of a user, or `<plugin>:<ID>` for somebody whom only another system knows.
"""

from abc import ABC, abstractmethod
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace

from bibliograph.access import Access
from bibliograph.library_api import Contribution, Statement


@dataclass(frozen=True)
class KnownPerson:
    """What is known about a person."""

    name: str = ""
    """Empty if nobody knows it, for example because the user was deleted"""
    address: str = ""
    """Address of a profile on the web, which identifies the person in the knowledge graph. Empty if there is none"""
    user: str = ""
    """ID of the user in Bibliograph. Empty if the person is none, or not any more"""


class PeopleDirectory(ABC):
    """Knows people in another system. Plugins provide it."""

    @abstractmethod
    def describe(self, people: Collection[str]) -> Mapping[str, KnownPerson]:
        """What the system knows about people. It is called for each query, so it must not ask the web.

        Args:
            people: IDs of users, and people whom other systems know. Leave out those that this system does not know
        """


class PeopleFacts(ABC):
    """Adds private statements about users to the knowledge graph, for example a link with an author. Plugins provide it."""

    @abstractmethod
    def facts(self, addresses: Mapping[str, str]) -> Iterable[Statement]:
        """What only managers and administrators may query. It is called for each query, so it must not ask the web.

        Args:
            addresses: The addresses of users in the knowledge graph, by their IDs

        Returns:
            Statements with a `subject`
        """


def recorded_people(contributions: Iterable[Contribution]) -> dict[str, KnownPerson]:
    """Those who are in contributions, with what was recorded about them."""
    return {each.person: KnownPerson(each.name, each.address) for each in contributions}


def describe_people(
    people: Mapping[str, KnownPerson], access: Access, directories: Iterable[PeopleDirectory]
) -> dict[str, KnownPerson]:
    """Put together what is known about people. Users have the name that they have in Bibliograph.

    Args:
        people: Those to describe, with what was recorded, see `recorded_people`. All are in the result
        access: Knows the users
        directories: Those of all plugins
    """
    found: dict[str, KnownPerson] = {}
    for directory in directories:
        found = {**directory.describe(people.keys()), **found} if people else found
    ids = {person: found[person].user or person if person in found else person for person in people}
    users = access.find_users(ids.values())
    result = {}
    for person, user_id in ids.items():
        known, user = found.get(person, people[person]), users.get(user_id)
        result[person] = replace(
            known, user=user.id if user else "", name=(user.name or user.username) if user else known.name
        )
    return result
