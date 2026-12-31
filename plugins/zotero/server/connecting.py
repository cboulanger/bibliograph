"""Libraries that users connect with their own keys."""

import threading
from collections.abc import Callable
from typing import Literal

from bibliograph.plugin_api import (
    InvalidRequest,
    LibrariesChanged,
    Library,
    LibrarySettings,
    LibraryUnavailable,
    PluginContext,
    SecretService,
    User,
)
from pydantic import BaseModel, Field, JsonValue
from zotero_replica import AccessDenied, KeyLibraries, LibraryId, Remote, ReplicaError, libraries_of_key

from .errors import translated
from .settings import KIND, NO_OWNER_KEY, FileMode, KeySource, LibraryConfig, Mode, address_of

KEY = "key"
"""ID of the service in the secret store"""


class Choice(BaseModel):
    """A library in Zotero that the user can connect."""

    address: str
    """For example `groups/7`"""
    name: str
    """For the library of the user, the name of the user in Zotero"""
    type: Literal["user", "private", "public"]
    """The library of the user, or a group"""
    items: int | None
    """How many items Zotero counts, null if it does not say"""
    can_edit: bool


class Present(BaseModel):
    """A library of the key that the user has in Bibliograph already."""

    name: str
    shared_by: str
    """Name of its owner. Empty: it belongs to the user, or to nobody"""


class Account(BaseModel):
    """What the key of a user gives access to."""

    state: Literal["no_key", "refused", "unavailable", "ready"]
    """`refused`: Zotero does not know the key any more. `unavailable`: Zotero does not answer"""
    username: str = ""
    """In Zotero"""
    libraries: list[Choice] = []
    """Those that the user does not have in Bibliograph"""
    present: list[Present] = []


class NewKey(BaseModel):
    """A key for Zotero."""

    value: str = Field(min_length=1, max_length=200, repr=False)


class NewLibrary(BaseModel):
    """A library to connect."""

    address: str = Field(max_length=500)
    name: str = Field(max_length=200)
    key_source: KeySource
    api_key: str = Field(default="", max_length=200, repr=False)
    """Only with the source `library`. Empty: the library is public"""
    mode: Mode = Mode.COPY
    files: FileMode = FileMode.ON_DEMAND


class Created(BaseModel):
    """What was created."""

    id: str


class Connector:
    """Knows the keys of users, and creates libraries that use them."""

    def __init__(self, context: PluginContext, settings: LibrarySettings, endpoint: Callable[[], str]):
        """
        Args:
            context: The context of the plugin
            settings: The settings of libraries
            endpoint: Returns the address of the web API
        """
        self._context = context
        self._settings = settings
        self._endpoint = endpoint
        self._creating = threading.Lock()
        context.secrets.register(
            SecretService(
                KEY,
                {"en": "Zotero"},
                description={
                    "en": "For the libraries in Zotero that you connect. Others with whom you share such a library use it with this key too, but cannot see the key.",
                    "de": "Für die Bibliotheken in Zotero, die Sie verbinden. Andere, mit denen Sie eine solche Bibliothek teilen, nutzen sie auch mit diesem Schlüssel, können den Schlüssel aber nicht sehen.",
                },
                help_url="https://www.zotero.org/settings/keys",
                used_by=self._used_by,
            )
        )

    # Libraries with the key of their owner

    def config(self, library_id: str) -> LibraryConfig:
        """The settings of a library, with the key that applies.

        Raises:
            LibraryUnavailable: If the settings are not complete
        """
        return LibraryConfig.read(self._settings.of(library_id), self._owner_key)

    def address(self, library_id: str) -> LibraryId:
        """Which library in Zotero it is.

        Raises:
            LibraryUnavailable: If nobody has entered it yet
        """
        return address_of(self._settings.of(library_id))

    def uses_owner_key(self, library_id: str) -> bool:
        """Whether a library uses the key of its owner."""
        return self._settings.of(library_id).text("key_source") == KeySource.OWNER

    def with_owner_key(self) -> list[Library]:
        """All libraries that use the key of their owner."""
        return [each for each in self._ours() if self.uses_owner_key(each.id)]

    def sharing_notice(self, library_id: str) -> dict[str, str]:
        """What the window for sharing says about the key."""
        if not self.uses_owner_key(library_id):
            return {}
        return {
            "en": "Everybody whom you add uses this library with the owner's key for Zotero. Zotero shows the owner as the author of their changes.",
            "de": "Alle, die Sie hinzufügen, nutzen diese Bibliothek mit dem Schlüssel des Besitzers für Zotero. Zotero zeigt den Besitzer als Urheber ihrer Änderungen.",
        }

    def check_owner(self, library_id: str, user: User) -> None:
        """Refuse a new owner whose key does not reach the library."""
        if not self.uses_owner_key(library_id):
            return
        key = self._key_of(user)
        if not key:
            raise InvalidRequest(
                "The library uses the key for Zotero of its owner, and this user has not stored one. The user can do this in the menu with the own name, 'API keys'"
            )
        self._check_key(self.address(library_id), key)

    def _ours(self) -> list[Library]:
        return [each for each in self._context.libraries.list() if each.kind == KIND]

    def _owner_key(self, library_id: str) -> str:
        owner = self._context.access.owner(library_id)
        return self._key_of(owner) if owner else ""

    def _key_of(self, user: User) -> str:
        return self._context.secrets.find(KEY, user) or ""

    def _used_by(self, user: User) -> list[str]:
        return [each.name for each in self.with_owner_key() if self._context.access.owner(each.id) == user]

    def _check_key(self, address: LibraryId, key: str) -> None:
        """Raise an error if a library cannot be read with a key, or without one."""
        remote = Remote(address, key or None, endpoint=self._endpoint())
        try:
            with translated():
                access = remote.access()
        finally:
            remote.close()
        if not access.can_read:
            raise InvalidRequest("The key does not allow reading this library in Zotero")

    # Connecting

    def account(self, user: User) -> Account:
        """What the key of a user reaches."""
        self._context.access.require_creator(user)
        key = self._key_of(user)
        if not key:
            return Account(state="no_key")
        try:
            return self._account(user, libraries_of_key(key, endpoint=self._endpoint()))
        except AccessDenied:
            return Account(state="refused")
        except ReplicaError:
            return Account(state="unavailable")

    def change_key(self, user: User, key: str) -> Account:
        """Store a key that Zotero knows, and return what it reaches."""
        self._context.access.require_creator(user)
        key = _checked(key)
        with translated():
            reached = libraries_of_key(key, endpoint=self._endpoint())
        self._context.secrets.set(KEY, user, key)
        return self._account(user, reached)

    def _account(self, user: User, reached: KeyLibraries) -> Account:
        present: dict[str, Present] = {}
        for each in self._context.access.libraries(user):
            if self._context.libraries.get(each.id).kind != KIND:
                continue
            try:
                path = self.address(each.id).path
            except LibraryUnavailable:
                continue
            is_foreign = each.owner is not None and each.owner != user
            shared_by = each.owner.name if is_foreign and each.owner else ""
            if path not in present or not shared_by:
                present[path] = Present(name=each.name, shared_by=shared_by)
        paths = {each.library.path for each in reached.libraries}
        return Account(
            state="ready",
            username=reached.username,
            libraries=[
                Choice(
                    address=each.library.path,
                    name=each.name,
                    type="user" if each.library.kind == "user" else "public" if each.is_public else "private",
                    items=each.items,
                    can_edit=each.can_write,
                )
                for each in reached.libraries
                if each.library.path not in present
            ],
            present=[library for path, library in present.items() if path in paths],
        )

    def connect(self, user: User, new: NewLibrary) -> Created:
        """Create a library, and connect it if the key reaches it."""
        access = self._context.access
        access.require_creator(user)
        try:
            address = LibraryId.parse(new.address)
        except ValueError as error:
            raise InvalidRequest(str(error)) from error
        is_own = new.key_source is KeySource.OWNER
        key = self._key_of(user) if is_own else _checked(new.api_key)
        if is_own and not key:
            raise InvalidRequest(NO_OWNER_KEY)
        self._check_key(address, key)
        values: dict[str, JsonValue] = {
            "address": address.path,
            "key_source": new.key_source.value,
            "mode": new.mode.value,
            "files": new.files.value,
        }
        if key and not is_own:
            values["api_key"] = key
        with self._creating:  # A second click must not create a second library
            self._refuse_second(user, address)
            library = self._context.libraries.add_for(user, new.name, KIND)
            try:
                self._settings.change(library.id, values)
            except Exception:
                self._context.libraries.delete(library.id, forever=True)
                raise
        self._context.emit(LibrariesChanged())
        return Created(id=library.id)

    def _refuse_second(self, user: User, address: LibraryId) -> None:
        for each in self._ours():
            if self._context.access.owner(each.id) != user:
                continue
            try:
                is_same = self.address(each.id) == address
            except LibraryUnavailable:
                continue
            if is_same:
                raise InvalidRequest(f"You have connected this library already: '{each.name}'")


def _checked(key: str) -> str:
    """A key without spaces around it, refused if it cannot be part of a request."""
    key = key.strip()
    if not (key.isascii() and key.isprintable()):
        raise InvalidRequest("This is not a key for Zotero")
    return key
