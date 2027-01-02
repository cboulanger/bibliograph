"""Users connect their account with their ORCID iD, which ORCID confirms. Nobody can log in with it."""

import secrets
from collections.abc import Iterable, Mapping
from urllib.parse import urlencode

from bibliograph.plugin_api import (
    Access,
    Answer,
    ClientEvent,
    Forbidden,
    Identity,
    InvalidRequest,
    ObjectKind,
    PluginContext,
    PluginSettings,
    SecretScope,
    SecretService,
    SettingField,
    SettingOption,
    SiteVisits,
    Statement,
    User,
    VisitHandler,
    VisitProgress,
    VisitStarted,
    WebService,
    orcid_pid,
    own_address,
)
from fastapi import Request, Response
from pydantic import BaseModel, Field, JsonValue

from .lookup import ORCID

CALLBACK = "/orcid/callback"
"""Where ORCID sends users afterwards, below the address of this installation"""
SECRET = "client_secret"
"""ID of the service in the secret store"""
ACCOUNT = "http://xmlns.com/foaf/0.1/account"
"""Leads from a person to an account of this person"""
ADDRESS, CLIENT_ID, SITE = "address", "client_id", "site"
SITES = {"orcid": "https://orcid.org", "sandbox": "https://sandbox.orcid.org"}

FIELDS = [
    SettingField(
        id=ADDRESS,
        labels={"en": "Address of this server", "de": "Adresse dieses Servers"},
        help={
            "en": "Fill in these fields so that users can connect their account with their ORCID iD. Enter the address at which users open Bibliograph, such as https://bibliograph.example.org. ORCID needs a redirect URI: it is this address, followed by /orcid/callback.",
            "de": "Füllen Sie diese Felder aus, damit Benutzer ihr Konto mit ihrer ORCID iD verbinden können. Geben Sie die Adresse ein, unter der Benutzer Bibliograph öffnen, etwa https://bibliograph.example.org. ORCID braucht einen „Redirect URI“: Das ist diese Adresse, gefolgt von /orcid/callback.",
        },
    ),
    SettingField(
        id=CLIENT_ID,
        labels={"en": "Client ID", "de": "Client-ID"},
        help={
            "en": "ORCID shows it after the registration, under https://orcid.org/developer-tools. The client secret belongs below, under “Passwords and keys”. Then the button for checking tells whether ORCID accepts both.",
            "de": "ORCID zeigt sie nach der Registrierung, unter https://orcid.org/developer-tools. Das „Client Secret“ gehört nach unten, unter „Passwörter und Schlüssel“. Danach zeigt der Knopf zum Prüfen, ob ORCID beides annimmt.",
        },
    ),
    SettingField(
        id=SITE,
        kind="choice",
        default="orcid",
        labels={"en": "Registered at", "de": "Registriert bei"},
        help={
            "en": "The sandbox is a copy of ORCID for trying things out. Its iDs belong to nobody, and it needs a registration of its own.",
            "de": "Die Sandbox ist eine Kopie von ORCID zum Ausprobieren. Ihre iDs gehören niemandem, und sie braucht eine eigene Registrierung.",
        },
        options=[
            SettingOption(value="orcid", labels={"en": "ORCID"}),
            SettingOption(value="sandbox", labels={"en": "Sandbox of ORCID", "de": "Sandbox von ORCID"}),
        ],
    ),
]


class Changed(ClientEvent, name="orcid.changed"):
    """ORCID has answered a user, or an administrator has changed the registration."""

    owner: str | None = Field(default=None, exclude=True)
    """Null: this concerns all users"""

    def visible_to(self, user: User, access: Access) -> bool:
        return self.owner in (None, user.id)


class Connected(BaseModel):
    """The ORCID iD of a user."""

    address: str
    """The whole address, such as `https://orcid.org/0000-0002-1825-0097`"""
    name: str
    """Empty if the user does not show it at ORCID"""
    since: float
    """Seconds since 1970"""


class OrcidAccount(BaseModel):
    """What a user has to do with ORCID."""

    can_connect: bool
    connected: Connected | None


class _Token(Answer):
    """What ORCID answers. The token itself is ignored, because nothing needs it."""

    orcid: str = ""
    name: str = ""


class Accounts:
    """Connects users with their iDs."""

    def __init__(self, context: PluginContext):
        self._context = context
        self.settings = PluginSettings(
            context.plugin_id,
            context.settings,
            FIELDS,
            validate=_validate,
            changed=self.announce,
            check=self._check,
        )
        context.secrets.register(
            SecretService(
                SECRET,
                {"en": "ORCID: client secret"},
                SecretScope.INSTALLATION,
                description={
                    "en": "Only necessary so that users can connect their account with their ORCID iD. ORCID shows it after the registration. It is personal: another administrator needs an own one.",
                    "de": "Nur nötig, damit Benutzer ihr Konto mit ihrer ORCID iD verbinden können. ORCID zeigt es nach der Registrierung. Es ist persönlich: Eine andere Person, die diesen Server verwaltet, braucht ein eigenes.",
                },
                help_url="https://orcid.org/developer-tools",
            )
        )
        self._visits = SiteVisits[Identity, VisitProgress](
            "ORCID", CALLBACK, VisitProgress, lambda user, visit: context.emit(Changed(owner=user.id))
        )
        context.on_stop(self._visits.stop)

    def announce(self) -> None:
        """The registration is another one."""
        self._context.emit(Changed())

    def read(self, user: User) -> OrcidAccount:
        """The iD of a user, and whether the user can connect one."""
        access = self._context.access
        found = access.connected_account(user, self._context.plugin_id)
        return OrcidAccount(
            can_connect=self._is_registered() and not access.is_guest(user),
            connected=Connected(address=found.identity.subject, name=found.identity.name, since=found.since)
            if found
            else None,
        )

    def facts(self, addresses: Mapping[str, str]) -> Iterable[Statement]:
        """That a person in ORCID has an account here, for the private part of the knowledge graph.

        Args:
            addresses: The addresses of users, by their IDs
        """
        for user, found in self._context.access.connected_accounts(self._context.plugin_id).items():
            if user in addresses:
                yield Statement(subject=found.subject, predicate=ACCOUNT, kind=ObjectKind.IRI, object=addresses[user])

    def begin(self, request: Request, response: Response, user: User) -> VisitStarted:
        """Prepare a visit to ORCID, which then says who the user is."""
        if self._context.access.is_guest(user):
            raise Forbidden("Guests cannot connect an ORCID iD")
        if not self._is_registered():
            raise InvalidRequest("An administrator has to register this server at ORCID first")
        address, site, client_id = self._address(), self._site(), self.settings.text(CLIENT_ID)
        state = secrets.token_urlsafe(32)
        query = {
            "client_id": client_id,
            "response_type": "code",
            "scope": "/authenticate",
            "redirect_uri": f"{address}{CALLBACK}",
            "state": state,
        }

        def finish(found: Identity) -> VisitProgress:
            self._context.access.connect(user, self._context.plugin_id, found, for_login=False)
            return VisitProgress(state="done")

        return self._visits.begin(
            request,
            response,
            user,
            VisitHandler(finish),
            address=address,
            page=f"{site}/oauth/authorize?{urlencode(query)}",
            key=state,
            ask=lambda code: self._ask(site, client_id, address, code),
        )

    def receive(self, request: Request, state: str, code: str) -> Response:
        """The user comes back. Without a code, the user has not agreed."""
        return self._visits.receive(request, state, code, address=self._address())

    def progress(self, visit: str, user: User) -> VisitProgress:
        """What has become of a visit."""
        return self._visits.progress(visit, user)

    def cancel(self, visit: str, user: User) -> None:
        """Do not wait for ORCID any more."""
        self._visits.cancel(visit, user)

    def disconnect(self, user: User) -> None:
        """Forget the iD of a user."""
        self._context.access.disconnect(user, self._context.plugin_id, for_login=False)

    def _ask(self, site: str, client_id: str, address: str, code: str) -> Identity:
        """Exchange the code for the iD."""
        if not code:
            raise InvalidRequest("ORCID has not told who you are, because you have not agreed")
        form = {
            "client_id": client_id,
            "client_secret": self._context.secrets.get(SECRET, None),
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": f"{address}{CALLBACK}",
        }
        token = self._web(site).post(_Token, "/oauth/token", form)
        pid = orcid_pid(token.orcid)
        if pid is None:
            raise InvalidRequest("ORCID has not told who you are. Please try again")
        # An iD of the sandbox must not look like the one of a real person
        return Identity(subject=f"{site}/{pid.removeprefix(ORCID)}", name=token.name.strip())

    def _check(self) -> str:
        """Ask for a token for public data, which changes nothing and needs no user."""
        if not self._is_registered():
            raise InvalidRequest("Please enter the address, the client ID and the client secret first")
        form = {
            "client_id": self.settings.text(CLIENT_ID),
            "client_secret": self._context.secrets.get(SECRET, None),
            "grant_type": "client_credentials",
            "scope": "/read-public",
        }
        self._web(self._site()).post_form("/oauth/token", form)
        return (
            f"ORCID accepts the client ID and the client secret. Its redirect URI has to be {self._address()}{CALLBACK}"
        )

    def _is_registered(self) -> bool:
        texts = [self.settings.text(field) for field in (ADDRESS, CLIENT_ID)]
        return all(texts) and self._context.secrets.find(SECRET, None) is not None

    def _address(self) -> str:
        text = self.settings.text(ADDRESS)
        return own_address(text) if text else ""

    def _site(self) -> str:
        return SITES[self.settings.text(SITE)]

    def _web(self, site: str) -> WebService:
        return self._context.web("ORCID", site)


def _validate(values: Mapping[str, JsonValue]) -> None:
    if address := values[ADDRESS]:
        own_address(str(address))
    client_id = str(values[CLIENT_ID])
    if not (client_id.isascii() and client_id.isprintable()) or " " in client_id:
        raise InvalidRequest("This is not a client ID of ORCID")
