"""Libraries that users connect with their own keys."""

import hashlib
import threading
from collections.abc import Callable
from typing import Literal
from urllib.parse import urlsplit

from bibliograph.plugin_api import (
    Forbidden,
    InvalidRequest,
    LibrariesChanged,
    Library,
    LibrarySettings,
    LibraryUnavailable,
    NotFound,
    PluginContext,
    SecretService,
    User,
)
from pydantic import BaseModel, Field, JsonValue
from zotero_replica import (
    AccessDenied,
    Identity,
    KeyLibraries,
    KeyRequest,
    LibraryId,
    Remote,
    ReplicaError,
    delete_key,
    libraries_of_key,
)

from .approval import Handler, Progress
from .errors import translated
from .people import Profiles
from .registration import Registrar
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
    can_request_key: bool = False
    """Whether Zotero can send a new key here, because this server is registered there"""
    username: str = ""
    """In Zotero"""
    libraries: list[Choice] = []
    """Those that the user does not have in Bibliograph"""
    present: list[Present] = []


class NewKey(BaseModel):
    """A key for Zotero."""

    value: str = Field(min_length=1, max_length=200, repr=False)


class WantedRights(BaseModel):
    """What the user wants the new key to allow. Zotero shows it, and the user can change it there."""

    library: Literal["read", "write"] = "write"
    groups: Literal["none", "read", "write"] = "write"
    notes: bool = True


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

    def __init__(
        self,
        context: PluginContext,
        settings: LibrarySettings,
        endpoint: Callable[[], str],
        registrar: Registrar,
        reconnect: Callable[[User], None],
        profiles: Profiles,
    ):
        """
        Args:
            context: The context of the plugin
            settings: The settings of libraries
            endpoint: Returns the address of the web API
            registrar: Knows whether users can get keys from Zotero
            reconnect: Called when the key of a user is another one
            profiles: Remembers who the users are at Zotero
        """
        self._profiles = profiles
        self._registrar = registrar
        self._reconnect = reconnect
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
                used_by=self.libraries_with_key_of,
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

    def libraries_with_key_of(self, user: User) -> list[str]:
        """Names of the libraries that use the key of a user."""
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
        can_request_key = self._registrar.is_complete()
        key = self._key_of(user)
        if not key:
            return Account(state="no_key", can_request_key=can_request_key)
        try:
            reached = libraries_of_key(key, endpoint=self._endpoint())
        except AccessDenied:
            return Account(state="refused", can_request_key=can_request_key)
        except ReplicaError:
            return Account(state="unavailable", can_request_key=can_request_key)
        self._profiles.note_owner(user.id, Identity(reached.user_id, reached.username))
        return self._account(user, reached)

    def change_key(self, user: User, key: str) -> Account:
        """Store a key that Zotero knows, and return what it reaches."""
        self._context.access.require_creator(user)
        key = _checked(key)
        with translated():
            reached = libraries_of_key(key, endpoint=self._endpoint())
        self._replace_key(user, key, is_ours=False)
        self._profiles.note_owner(user.id, Identity(reached.user_id, reached.username))
        return self._account(user, reached)

    # Keys that Zotero sends

    def key_request(self, user: User, rights: WantedRights) -> tuple[Handler, KeyRequest]:
        """What to ask Zotero for, and what to do with the key."""
        self._context.access.require_creator(user)
        handler = Handler(
            finish=lambda identity: self._receive_key(user, identity),
            accept=lambda identity: self._accept_key(user, identity),
            discard=self._discard_key,
        )
        host = urlsplit(self._registrar.read().address).netloc
        request = KeyRequest(
            name=f"Bibliograph ({host})",
            library=True,
            notes=rights.notes,
            write=rights.library == "write",
            groups=rights.groups,
        )
        return handler, request

    def _receive_key(self, user: User, identity: Identity) -> Progress:
        """Store a new key, unless libraries would stop working. Then the user has to decide."""
        self._context.access.require_creator(user)
        if not identity.api_key:
            raise InvalidRequest("Zotero has not sent a key")
        lost = []
        for library in self.with_owner_key():
            if self._context.access.owner(library.id) == user:
                try:
                    self._check_key(self.address(library.id), identity.api_key)
                except (Forbidden, InvalidRequest, NotFound):
                    lost.append(library.name)
                except LibraryUnavailable:
                    continue
        if lost:
            return _progress("question", identity, lost)
        return self._accept_key(user, identity)

    def _accept_key(self, user: User, identity: Identity) -> Progress:
        self._replace_key(user, identity.api_key, is_ours=True)
        self._profiles.note_owner(user.id, Identity(identity.user_id, identity.username))
        return _progress("done", identity)

    def _replace_key(self, user: User, key: str, *, is_ours: bool) -> None:
        """Store another key. If the previous one was made for this installation, nobody needs it any more.

        Args:
            user: The user
            key: The new key
            is_ours: Whether Zotero has made it for this installation, and not the user
        """
        before = self._key_of(user)
        was_ours = bool(before) and self._context.settings.get(_mark(user.id)) == _digest(before)
        self._context.secrets.set(KEY, user, key)
        if before != key:
            if is_ours:
                # If the user replaces the key in "API keys", the mark does not fit any more
                self._context.settings.set(_mark(user.id), _digest(key))
            else:
                self._context.settings.delete(_mark(user.id))
        self._reconnect(user)
        if was_ours and before != key:
            try:
                self._delete_key(before)
            except ReplicaError as error:
                self._context.logger.warning("The previous key could not be deleted at Zotero: %s", error)

    def _discard_key(self, identity: Identity) -> None:
        with translated():
            self._delete_key(identity.api_key)

    def _delete_key(self, key: str) -> None:
        if key:
            delete_key(key, endpoint=self._endpoint())

    def forget_user(self, user_id: str) -> None:
        """Forget what is known about the key of a user who was deleted."""
        self._context.settings.delete(_mark(user_id))
        self._profiles.note_owner(user_id, None)

    def learn_owner(self, user_id: str) -> None:
        """The user has changed the key in "API keys"."""
        user = self._context.access.find_users([user_id]).get(user_id)
        if user:
            self._profiles.learn_owner(user_id, self._key_of(user), self._endpoint())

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
            can_request_key=self._registrar.is_complete(),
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


def _progress(state: Literal["done", "question"], identity: Identity, libraries: list[str] | None = None) -> Progress:
    return Progress(state=state, username=identity.username, user_id=identity.user_id, libraries=libraries or [])


def _mark(user_id: str) -> str:
    """The setting with the digest of the key, if Zotero has made it for this installation."""
    return f"own-key.{user_id}"


def _digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _checked(key: str) -> str:
    """A key without spaces around it, refused if it cannot be part of a request."""
    key = key.strip()
    if not (key.isascii() and key.isprintable()):
        raise InvalidRequest("This is not a key for Zotero")
    return key
