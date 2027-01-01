"""The registration of this installation as an application at Zotero, which users need to get keys without copying them."""

from collections.abc import Callable
from enum import StrEnum
from urllib.parse import urlsplit

from bibliograph.plugin_api import InvalidRequest, PluginContext, SecretScope, SecretService, User
from pydantic import BaseModel, Field
from zotero_replica import REGISTRATION_PAGE, App, OAuth

SECRET = "app"
"""ID of the service in the secret store"""
CALLBACK = "/zotero/callback"
"""Where Zotero sends users afterwards, below the address of this installation"""
_SETTING = "registration"


class WhoMaySignIn(StrEnum):
    """Who can use the account at Zotero to sign in to Bibliograph."""

    NOBODY = "nobody"
    USERS = "users"
    """Everybody who has an account here"""
    AFTER_APPROVAL = "after_approval"
    """Also new users, whom an administrator has to approve"""
    EVERYBODY = "everybody"
    """Also new users, at once"""


class Registration(BaseModel):
    """What Zotero and this installation know about each other, without the secret."""

    address: str = ""
    """Of this installation, as users enter it, without a slash at the end"""
    client_key: str = ""
    has_secret: bool = False
    sign_in: WhoMaySignIn = WhoMaySignIn.USERS
    page: str = REGISTRATION_PAGE
    """Where the application is registered at Zotero"""


class NewRegistration(BaseModel):
    """What an administrator has entered."""

    address: str = Field(max_length=500)
    client_key: str = Field(max_length=200)
    client_secret: str = Field(default="", max_length=200, repr=False)
    """Empty: the present one stays"""
    sign_in: WhoMaySignIn = WhoMaySignIn.USERS


class Registrar:
    """Stores the registration."""

    def __init__(self, context: PluginContext, website: Callable[[], str]):
        """
        Args:
            context: The context of the plugin
            website: Returns the address of Zotero's web site
        """
        self._context = context
        self._website = website
        context.secrets.register(
            SecretService(
                SECRET,
                {"en": "Zotero: registration of this server", "de": "Zotero: Registrierung dieses Servers"},
                scope=SecretScope.INSTALLATION,
                description={
                    "en": "The client secret that Zotero shows after the registration. See “Registration at Zotero” in the menu “Admin”.",
                    "de": "Das „Client Secret“, das Zotero nach der Registrierung zeigt. Siehe „Registrierung bei Zotero“ im Menü „Admin“.",
                },
                help_url=REGISTRATION_PAGE,
            )
        )

    def read(self) -> Registration:
        """The present registration."""
        stored = Registration.model_validate(self._context.settings.get(_SETTING, {}))
        return stored.model_copy(update={"has_secret": self._secret() is not None})

    def store(self, user: User, new: NewRegistration) -> Registration:
        """Change the registration."""
        address, client_key, secret = _address(new.address), new.client_key.strip(), new.client_secret.strip()
        for text in (client_key, secret):
            if not (text.isascii() and text.isprintable()):
                raise InvalidRequest("This is not a client key or client secret of Zotero")
        if not client_key:
            raise InvalidRequest("Please enter the client key that Zotero shows")
        if not secret and self._secret() is None:
            raise InvalidRequest("Please enter the client secret that Zotero shows")
        if secret:
            self._context.secrets.set(SECRET, user, secret)
        self._context.settings.set(
            _SETTING, {"address": address, "client_key": client_key, "sign_in": new.sign_in.value}
        )
        return self.read()

    def remove(self, user: User) -> None:
        """Forget the registration. Keys that users have got stay valid."""
        self._context.settings.delete(_SETTING)
        self._context.secrets.delete(SECRET, user)

    def is_complete(self) -> bool:
        """Whether users can be sent to Zotero."""
        found = self.read()
        return bool(found.client_key and found.has_secret)

    def oauth(self) -> OAuth:
        """The connection with the web site of Zotero."""
        secret = self._secret()
        found = self.read()
        if not found.client_key or secret is None:
            raise InvalidRequest("An administrator has to register this server at Zotero first")
        return OAuth(App(found.client_key, secret), website=self._website())

    def _secret(self) -> str | None:
        return self._context.secrets.find(SECRET, None)


def _address(text: str) -> str:
    """The address of this installation in its usual form, refused if Zotero could not send anybody there safely."""
    text = text.strip().rstrip("/")
    try:
        parts = urlsplit(text)
        host, _ = parts.hostname, parts.port
    except ValueError as error:
        raise InvalidRequest("This is not an address on the web") from error
    is_plain = text.isascii() and text.isprintable() and " " not in text and '"' not in text and ";" not in text
    if not host or not is_plain or parts.query or parts.fragment or parts.username is not None:
        raise InvalidRequest("This is not an address on the web")
    is_here = host in ("localhost", "127.0.0.1", "::1")
    if parts.scheme != "https" and not (parts.scheme == "http" and is_here):
        raise InvalidRequest("The address has to start with https://, except on your own computer")
    return text
