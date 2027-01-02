"""Libraries in Zotero, either used directly or with a local copy that is synchronized."""

from collections import defaultdict
from collections.abc import Mapping
from typing import Annotated

from bibliograph.plugin_api import (
    CurrentUser,
    ExternalLogin,
    InvalidRequest,
    ItemAddresses,
    Library,
    LibraryContent,
    LibraryDeleted,
    LibraryProvider,
    LibrarySettings,
    LibraryStore,
    LibraryUnavailable,
    LibraryValues,
    NotFound,
    PeopleDirectory,
    Permission,
    PluginContext,
    PluginSettings,
    QueryLanguage,
    RemoteLibrary,
    Schema,
    Search,
    SecretChanged,
    User,
    UserDeleted,
    VisitStarted,
    delete,
    get,
    note_text,
    on,
    on_start,
    post,
    provides,
    put,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from fastapi import Query, Request, Response
from pydantic import BaseModel, JsonValue
from zotero_replica import Data, Kind, LibraryId, Limit, Side

from .approval import Approvals, Progress, whoever
from .connecting import KEY, Account, Connector, Created, NewKey, NewLibrary, WantedRights
from .convert import to_content, zotero_schema
from .direct import DirectLibrary, DirectState
from .errors import translated
from .people import Profiles
from .registration import CALLBACK, NewRegistration, Registrar, Registration
from .relations import Translator
from .service import Service, Status, is_synchronized_elsewhere, storage_of
from .settings import (
    ENDPOINT_FIELD,
    KIND,
    LIBRARY_FIELDS,
    PLUGIN_FIELDS,
    WEBSITE_FIELD,
    Mode,
    address_of,
    check_values,
)
from .sign_in import Disconnection, SignIn, ZoteroAccount
from .synced import SyncedLibrary


class Difference(BaseModel):
    """A part of an item that was changed here and in Zotero."""

    name: str
    """A field, or another property of items in Zotero's web API such as `creators`"""
    mine: str
    theirs: str


class ConflictInfo(BaseModel):
    """An item that was changed here and in Zotero."""

    key: str
    type: str
    title: str
    is_deleted: bool
    """Somebody has deleted the item in Zotero"""
    differences: list[Difference]


class Decision(BaseModel):
    """Which version of an item to keep."""

    keep: Side
    """`local`: the one in Bibliograph, `remote`: the one in Zotero"""


class Provider(LibraryProvider):
    """Libraries of the kind `zotero`."""

    kind = KIND
    label = "Zotero"

    def __init__(self, context: PluginContext, service: Service, connector: Connector):
        self._context = context
        self._service = service
        self._connector = connector
        self._schemas: dict[bool, Schema] = {}
        self._states: defaultdict[str, DirectState] = defaultdict(DirectState)

    @property
    def schema(self) -> Schema:
        """That of our own libraries, with file names. In a library with a copy, names can have identifiers."""
        return self._schema(identifiers=True)

    def _schema(self, *, identifiers: bool) -> Schema:
        if identifiers not in self._schemas:
            own = self._context.service(LibraryStore).schema
            self._schemas[identifiers] = zotero_schema(own, identifiers=identifiers)
        return self._schemas[identifiers]

    def open(self, library: Library, user: User | None) -> RemoteLibrary | LibraryContent:
        """Open a library in the way that its settings say."""
        connection = self._service.connection(library.id)
        translator = Translator(library.id, connection.config.address.path, self._prefix_of, self._all_libraries)
        if connection.config.mode is Mode.DIRECT:
            return DirectLibrary(
                library.id,
                connection,
                self._states[f"{library.id} {connection.config.address.path}"],
                self._schema(identifiers=False),
                translator,
                self._parse,
                self._context.emit,
                self._service.report,
                self._context.private_predicates,
            )
        return SyncedLibrary(library.id, self._service, connection, self.schema, translator, in_background=user is None)

    def sharing_notice(self, library: Library) -> dict[str, str]:
        """Others use the library with the key of its owner."""
        return self._connector.sharing_notice(library.id)

    def check_owner(self, library: Library, user: User) -> None:
        """The key of the new owner has to reach the library."""
        self._connector.check_owner(library.id, user)

    def owner_changed(self, library: Library) -> None:
        """Use the key of the new owner."""
        if self._connector.uses_owner_key(library.id):
            self._service.reconnect(library.id)

    def web_page(self, library: Library) -> str:
        """The page of a group. Those of users have the name of the user in their address, which is not known here."""
        try:
            path = self._connector.address(library.id).path
        except LibraryUnavailable:
            return ""
        return f"https://www.zotero.org/{path}" if path.startswith("groups/") else ""

    def _prefix_of(self, library: str) -> str | None:
        found = (each.prefix(library) for each in self._context.services(ItemAddresses))
        return next((prefix for prefix in found if prefix), None)

    def _all_libraries(self) -> list[str]:
        return [library.id for library in self._context.libraries.list()]

    def _parse(self, text: str, schema: Schema) -> Search | None:
        if not text.strip():
            return None
        languages = self._context.services(QueryLanguage)
        if not languages:
            raise InvalidRequest("No plugin for searching is switched on")
        return languages[0].parse(text, schema)


class Addresses(ItemAddresses):
    """The addresses that Zotero itself uses for items, for example in its field for relations."""

    def __init__(self, context: PluginContext, settings: LibrarySettings):
        self._context = context
        self._settings = settings

    def prefix(self, library: str) -> str | None:
        """For example `http://zotero.org/groups/7/items/`."""
        try:
            if self._context.libraries.get(library).kind != KIND:
                return None
            return f"http://zotero.org/{address_of(self._settings.of(library)).path}/items/"
        except (NotFound, LibraryUnavailable):
            return None


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @provides(LibraryProvider)
    def provider(self) -> LibraryProvider:
        """Opens libraries."""
        context = self.context
        self._plugin_settings = PluginSettings(
            context.plugin_id, context.settings, PLUGIN_FIELDS, validate=self._check_endpoint
        )
        self._library_settings = LibrarySettings(
            context.plugin_id,
            context.library_settings,
            LIBRARY_FIELDS,
            kinds=[KIND],
            for_managers=True,
            validate=self._check_library,
            changed=lambda library_id: self._service.reconnect(library_id),
            check=self._try_library,
        )
        self._registrar = Registrar(context, lambda: self._plugin_settings.text(WEBSITE_FIELD))
        self._approvals = Approvals(context, self._registrar)
        context.on_stop(self._approvals.stop)
        self._profiles = Profiles(context)
        self._connector = Connector(
            context,
            self._library_settings,
            lambda: self._plugin_settings.text(ENDPOINT_FIELD),
            self._registrar,
            lambda user: self._reconnect_libraries_of(user.id),
            self._profiles,
        )
        self._sign_in = SignIn(context, self._registrar, self._approvals, self._connector)
        self._service = Service(
            context,
            self._connector.config,
            lambda: self._plugin_settings.text(ENDPOINT_FIELD),
            lambda library_id: context.service(LibraryStore).open(library_id, None).refresh(),
        )
        return Provider(context, self._service, self._connector)

    @provides(ExternalLogin)
    def external_login(self) -> ExternalLogin:
        """Users can sign in with their account at Zotero."""
        return self._sign_in

    @provides(PluginSettings)
    def plugin_settings(self) -> PluginSettings:
        """The address of the web API."""
        return self._plugin_settings

    @provides(LibrarySettings)
    def library_settings(self) -> LibrarySettings:
        """Which library in Zotero it is, and how it is used."""
        return self._library_settings

    @provides(PeopleDirectory)
    def people(self) -> PeopleDirectory:
        """Users have the address of their profile at Zotero in a knowledge graph."""
        return self._profiles

    @provides(ItemAddresses)
    def item_addresses(self) -> ItemAddresses:
        """Items of Zotero keep their address in a knowledge graph."""
        return Addresses(self.context, self._library_settings)

    @on_start
    def start(self) -> None:
        """Synchronize in the background from now on."""
        self._service.start()
        self.context.on_stop(self._service.stop)

    @on(LibraryDeleted)
    def forget_library(self, event: LibraryDeleted) -> None:
        """Delete the local copy."""
        self._service.forget(event.library)

    @on(SecretChanged)
    def use_other_key(self, event: SecretChanged) -> None:
        """The key of a user applies to all libraries that use it."""
        if event.service == f"{self.context.plugin_id}.{KEY}":
            self._reconnect_libraries_of(event.user)
            self._connector.learn_owner(event.user)

    @on(UserDeleted)
    def stop_using_key(self, event: UserDeleted) -> None:
        """Without an owner, there is no key."""
        self._connector.forget_user(event.user)
        self._reconnect_libraries_of(None)

    def _reconnect_libraries_of(self, user_id: str | None) -> None:
        for library in self._connector.with_owner_key():
            owner = self.context.access.owner(library.id)
            if (owner.id if owner else None) == user_id:
                self._service.reconnect(library.id)

    # Routes

    @get("/account")
    def account(self, user: CurrentUser) -> Account:
        """The libraries that the key of the user reaches, for somebody who wants to connect some of them."""
        return self._connector.account(user)

    @post("/key")
    def change_key(self, key: NewKey, user: CurrentUser) -> Account:
        """Store another key of the user, unless Zotero does not know it."""
        return self._connector.change_key(user, key.value)

    @post("/key-requests")
    def request_key(
        self, rights: WantedRights, user: CurrentUser, request: Request, response: Response
    ) -> VisitStarted:
        """Prepare the creation of a key at Zotero, which then arrives here by itself."""
        handler, key = self._connector.key_request(user, rights)
        return self._approvals.request(request, response, user, handler, key)

    @get("/own-account")
    def own_account(self, user: CurrentUser) -> ZoteroAccount:
        """Whether the user signs in with Zotero, and what the own key is used for."""
        return self._sign_in.account(user)

    @post("/own-account/request")
    def connect_account(self, user: CurrentUser, request: Request, response: Response) -> VisitStarted:
        """Ask Zotero who the user is, to let the user sign in with Zotero from then on."""
        return self._approvals.request(request, response, user, self._sign_in.connection_handler(user), None)

    @post("/own-account/disconnect", status_code=204)
    def disconnect_account(self, disconnection: Disconnection, user: CurrentUser) -> None:
        """Do not let the user sign in with Zotero any more. The key and the libraries stay."""
        if disconnection.password:
            self.context.access.set_first_password(user, disconnection.password)
        self.context.access.disconnect(user, self.context.plugin_id)

    @get("/requests/{request_id}")
    def request_progress(self, request_id: str, user: CurrentUser) -> Progress:
        """Whether the user has approved a request at Zotero."""
        return self._approvals.progress(request_id, user)

    @post("/requests/{request_id}/accept")
    def accept_request(self, request_id: str, user: CurrentUser) -> Progress:
        """Use the new key, although libraries stop working with it."""
        return self._approvals.accept(request_id, user)

    @delete("/requests/{request_id}", status_code=204)
    def cancel_request(self, request_id: str, user: CurrentUser) -> None:
        """Do not wait for Zotero any more."""
        self._approvals.cancel(request_id, user)

    @get(CALLBACK, Permission.PUBLIC, at_root=True, response_class=Response)
    def receive_answer(
        self,
        request: Request,
        oauth_token: Annotated[str, Query(max_length=500)] = "",
        oauth_verifier: Annotated[str, Query(max_length=500)] = "",
    ) -> Response:
        """Zotero sends users here. A cookie proves that the request was started in the same browser."""
        return self._approvals.receive(request, oauth_token, oauth_verifier, address=self._registrar.read().address)

    @get("/registration", Permission.ADMIN)
    def registration(self) -> Registration:
        """How this server is registered at Zotero, without the secret."""
        return self._registrar.read()

    @put("/registration", Permission.ADMIN)
    def register(self, new: NewRegistration, user: CurrentUser) -> Registration:
        """Store what Zotero shows after the registration."""
        return self._registrar.store(user, new)

    @delete("/registration", Permission.ADMIN, status_code=204)
    def unregister(self, user: CurrentUser) -> None:
        """Forget the registration. Keys that users have got stay valid."""
        self._registrar.remove(user)

    @post("/registration/trial", Permission.ADMIN)
    def try_registration(self, user: CurrentUser, request: Request, response: Response) -> VisitStarted:
        """Ask Zotero who the administrator is. This creates no key and changes nothing here."""
        return self._approvals.request(request, response, user, whoever(), None)

    @post("/own-libraries")
    def connect_library(self, new: NewLibrary, user: CurrentUser) -> Created:
        """Create a library of the user that is connected with one in Zotero. If this fails, nothing remains."""
        return self._connector.connect(user, new)

    @get("/libraries/{library}/status", Permission.VIEW)
    def status(self, library: str) -> Status | None:
        """How the library is connected with Zotero. Null for other libraries."""
        return self._service.status(library) if self._is_ours(library) else None

    @post("/libraries/{library}/synchronize", Permission.VIEW, status_code=204)
    def synchronize(self, library: str) -> None:
        """Synchronize the library now. Events tell about the progress."""
        self._require_ours(library)
        self._service.request(library)

    @get("/libraries/{library}/conflicts", Permission.EDIT)
    def conflicts(self, library: str, user: CurrentUser) -> list[ConflictInfo]:
        """The items that were changed here and in Zotero, for somebody who can decide."""
        self._require_ours(library)
        replica = self._service.connection(library).replica
        if replica is None:
            return []
        schema = self.context.service(LibraryStore).open(library, user).schema
        found = []
        for conflict in replica.conflicts():
            if conflict.kind is not Kind.ITEM:
                continue
            content = to_content(conflict.local, schema)
            theirs = conflict.remote or {}
            found.append(
                ConflictInfo(
                    key=conflict.key,
                    type=content.type,
                    title=content.fields.get(schema.field_for(content.type, "title") or "")
                    or _shown(conflict.local, "note"),
                    is_deleted=conflict.remote is None,
                    differences=[
                        Difference(name=name, mine=_shown(conflict.local, name), theirs=_shown(theirs, name))
                        for name in conflict.fields
                    ],
                )
            )
        return found

    @post("/libraries/{library}/conflicts/{key}", Permission.EDIT, status_code=204)
    def decide(self, library: str, key: str, decision: Decision, user: CurrentUser) -> None:
        """Keep one of the two versions of an item."""
        self._require_ours(library)
        replica = self._service.connection(library).replica
        if replica is None:
            raise NotFound("This library has no local copy")
        with translated():
            replica.resolve(Kind.ITEM, key, decision.keep)
        self.context.service(LibraryStore).open(library, user).refresh()
        self._service.request(library)
        self._service.report(library)

    def _is_ours(self, library_id: str) -> bool:
        return self.context.libraries.get(library_id).kind == KIND

    def _require_ours(self, library_id: str) -> None:
        if not self._is_ours(library_id):
            raise NotFound("This library does not belong to Zotero")

    # Settings

    @staticmethod
    def _check_endpoint(values: Mapping[str, JsonValue]) -> None:
        for name in (ENDPOINT_FIELD, WEBSITE_FIELD):
            if not str(values[name]).strip().startswith(("https://", "http://")):
                raise InvalidRequest("The address starts with https://")

    def _check_library(self, present: LibraryValues, changes: Mapping[str, JsonValue]) -> None:
        """Refuse what would lose data, or mix two libraries."""
        check_values(present, changes)
        before, after = (str(values["address"]) for values in (present.values(), {**present.values(), **changes}))
        has_key = self.context.access.owner(present.library_id) and present.secret("api_key")
        if before and before != after and has_key and not changes.get("api_key"):
            # Somebody else may have entered the key before the library was handed over, and it may open private libraries
            raise InvalidRequest("Please enter the key again if you choose another library in Zotero")
        replica = self._service.known(present.library_id)
        if replica is None:
            return
        values = {**present.values(), **changes}
        if is_synchronized_elsewhere(replica, LibraryId.parse(str(values["address"])).path):
            raise InvalidRequest(
                "This library has a copy of another library in Zotero already. Please create a new library instead"
            )
        pending = replica.pending()
        if values["mode"] != Mode.COPY and (pending.objects or pending.files):
            raise InvalidRequest(
                "There are changes that Zotero does not have yet. Please synchronize the library first"
            )
        moved = any(changes.get(name, value) != value for name, value in present.values().items() if name in _PLACES)
        if pending.files and storage_of(replica) and moved:
            raise InvalidRequest("There are files that Zotero does not have yet. Please synchronize the library first")

    def _try_library(self, library_id: str) -> str:
        """Connect with Zotero and with the storage, and say what is possible."""
        connection = self._service.connection(library_id)
        config = connection.config
        with translated():
            connection.forget_access()
            access = connection.access()
            if not access.can_read:
                raise InvalidRequest("The key does not allow reading this library")
            if connection.storage:
                connection.storage.check()
        parts = [f"Connected with the library '{access.library_name or config.address.path}'."]
        parts.append(
            "It can be read and changed."
            if access.can_write
            else f"It can only be read: {_LIMITS[access.limit or Limit.KEY]}"
        )
        if not access.can_read_notes:
            parts.append("The key does not show notes.")
        if connection.storage:
            parts.append("The storage for files works.")
        return " ".join(parts)


_LIMITS = {
    Limit.NO_KEY: "there is no key.",
    Limit.OTHER_USER: "it belongs to another user than the key.",
    Limit.KEY: "the key does not allow changes. Zotero sets the rights to each group separately from those to your own library.",
    Limit.ROLE: "the settings of the group in Zotero do not let the owner of the key change it.",
}

_PLACES = frozenset(
    {"files", "storage", "path", "webdav_url", "webdav_shared", "s3_endpoint", "s3_bucket", "s3_prefix"}
)
"""Settings that say where files are"""


def _shown(data: Data, name: str) -> str:
    """A property as text."""
    value = data.get(name)
    if isinstance(value, list):
        return "; ".join(_shown_entry(each) for each in value if isinstance(each, dict) or each)
    text = "" if value is None or value is False else str(value)
    return note_text(text) if name == "note" else text


def _shown_entry(value: JsonValue) -> str:
    if not isinstance(value, dict):
        return str(value)
    parts = [value.get("tag"), value.get("name"), value.get("lastName"), value.get("firstName")]
    return ", ".join(str(part) for part in parts if part)
