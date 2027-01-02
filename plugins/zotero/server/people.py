"""Who the users of Bibliograph are at Zotero, so that the knowledge graph can name them by their profile there."""

from collections.abc import Collection, Mapping

from bibliograph.plugin_api import KnownPerson, PeopleDirectory, PluginContext
from zotero_replica import AccessDenied, ReplicaError, owner_of_key, profile_address


class Profiles(PeopleDirectory):
    """Knows the names at Zotero of users who sign in with their account there, or have stored a key."""

    def __init__(self, context: PluginContext):
        self._context = context

    def describe(self, people: Collection[str]) -> Mapping[str, KnownPerson]:
        """The profile of users. The account with which they sign in comes before that of their key."""
        accounts = self._context.access.connected_accounts(self._context.plugin_id)
        found = {}
        for user_id in people:
            name = accounts[user_id].name if user_id in accounts else self._context.settings.get(_owner(user_id))
            address = profile_address(name) if isinstance(name, str) else ""
            if address:
                found[user_id] = KnownPerson(name=str(name), address=address, user=user_id)
        return found

    def note_owner(self, user_id: str, username: str) -> None:
        """Remember to whom the key of a user belongs at Zotero.

        Args:
            user_id: The user of Bibliograph
            username: The name at Zotero. Empty: it is not known any more
        """
        setting = _owner(user_id)
        if username and self._context.settings.get(setting) != username:
            self._context.settings.set(setting, username)
        elif not username:
            self._context.settings.delete(setting)

    def learn_owner(self, user_id: str, key: str | None, endpoint: str) -> None:
        """Ask Zotero to whom a new key belongs. If it does not answer, the name is learned later."""
        username = ""
        if key:
            try:
                username = owner_of_key(key, endpoint=endpoint).username
            except AccessDenied:
                pass
            except ReplicaError as error:
                self._context.logger.warning("Zotero does not tell to whom a key belongs: %s", error)
        self.note_owner(user_id, username)


def _owner(user_id: str) -> str:
    """The setting with the name of the owner of a key."""
    return f"key-owner.{user_id}"
