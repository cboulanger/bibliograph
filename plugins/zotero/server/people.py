"""Who the users of Bibliograph are at Zotero, so that the knowledge graph can name them by their profile there."""

from collections.abc import Collection, Mapping

from bibliograph.plugin_api import KnownPerson, PeopleDirectory, PluginContext, RemotePerson
from pydantic import JsonValue
from zotero_replica import AccessDenied, Author, Identity, ReplicaError, owner_of_key, profile_address

from .settings import KIND


def person_of(author: Author | None) -> RemotePerson | None:
    """A user of Zotero as Bibliograph notes them."""
    if author is None:
        return None
    return RemotePerson(id=f"{KIND}:{author.number}", name=author.name, address=author.address)


class Profiles(PeopleDirectory):
    """Knows who users are at Zotero if they sign in with their account there, or have stored a key."""

    def __init__(self, context: PluginContext):
        self._context = context

    def describe(self, people: Collection[str]) -> Mapping[str, KnownPerson]:
        """The profiles of users, and the users to whom accounts at Zotero belong.

        The account with which a user signs in comes before that of the key, which can belong to somebody else.
        """
        accounts, owners = self._accounts(), self._owners()
        known = {**owners, **accounts}
        found = {}
        for user, (_, name) in known.items():
            if user in people and profile_address(name):
                found[user] = KnownPerson(name, profile_address(name), user)
        for person in people:
            kind, _, number = person.partition(":")
            if kind != KIND:
                continue
            same = [user for user, (its_number, _) in known.items() if its_number == number]
            # Several users can have a key of the same account, but only one signs in with it
            same = [user for user in same if user in accounts] or same
            if len(same) == 1:
                name = known[same[0]][1]
                found[person] = KnownPerson(name, profile_address(name), same[0])
        return found

    def _accounts(self) -> dict[str, tuple[str, str]]:
        """Numbers and names at Zotero of those who sign in there, by the IDs of the users."""
        accounts = self._context.access.connected_accounts(self._context.plugin_id)
        return {user: (identity.subject, identity.name) for user, identity in accounts.items()}

    def _owners(self) -> dict[str, tuple[str, str]]:
        """The same of the owners of keys."""
        return {
            user: (str(owner["number"]), str(owner["name"]))
            for user, owner in self._context.settings.find(OWNER).items()
            if isinstance(owner, dict)
        }

    def note_owner(self, user_id: str, owner: Identity | None) -> None:
        """Remember to whom the key of a user belongs at Zotero.

        Args:
            user_id: The user of Bibliograph
            owner: The user at Zotero. None: it is not known any more
        """
        setting = f"{OWNER}{user_id}"
        if owner is None:
            self._context.settings.delete(setting)
            return
        value: JsonValue = {"number": owner.user_id, "name": owner.username}
        if self._context.settings.get(setting) != value:
            self._context.settings.set(setting, value)

    def learn_owner(self, user_id: str, key: str | None, endpoint: str) -> None:
        """Ask Zotero to whom a new key belongs. If it does not answer, this is learned later."""
        owner = None
        if key:
            try:
                owner = owner_of_key(key, endpoint=endpoint)
            except AccessDenied:
                pass
            except ReplicaError as error:
                self._context.logger.warning("Zotero does not tell to whom a key belongs: %s", error)
        self.note_owner(user_id, owner)


OWNER = "key-owner."
"""Beginning of the settings with the owners of keys. The ID of the user follows"""
