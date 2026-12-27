"""Login with the passwords of an LDAP server."""

from collections.abc import Mapping

from bibliograph.plugin_api import (
    ExternalUser,
    InvalidRequest,
    LoginProvider,
    PluginSettings,
    SecretScope,
    SecretService,
    ServiceUnavailable,
    SettingField,
    on_start,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from ldap3.core.exceptions import LDAPException
from pydantic import JsonValue

from .directory import DN, USERNAME, Directory, Options, check_filter, connector

PASSWORD = "password"

FIELDS = [
    SettingField(
        id="address",
        labels={"en": "Address", "de": "Adresse"},
        help={
            "en": "For example ldaps://ldap.example.org. Without an address, nobody can log in this way.",
            "de": "Zum Beispiel ldaps://ldap.example.org. Ohne Adresse kann sich niemand auf diese Weise anmelden.",
        },
    ),
    SettingField(
        id="encrypt",
        labels={"en": "Encrypt with StartTLS", "de": "Mit StartTLS verschlüsseln"},
        kind="boolean",
        default=True,
        help={
            "en": "Only for addresses with ldap://. If you switch it off, passwords can be read on the network.",
            "de": "Nur für Adressen mit ldap://. Wenn Sie es ausschalten, können Passwörter im Netz mitgelesen werden.",
        },
    ),
    SettingField(
        id="bind_dn",
        labels={"en": "User who searches", "de": "Suchender Benutzer"},
        help={
            "en": "Distinguished name of the user who may search for others. The password is a key of this plugin. Leave it empty if the server lets everybody search.",
            "de": "Distinguished Name des Benutzers, der andere suchen darf. Das Passwort ist ein Schlüssel dieses Plugins. Leer lassen, wenn der Server jeden suchen lässt.",
        },
    ),
    SettingField(
        id="base",
        labels={"en": "Users are below", "de": "Benutzer liegen unter"},
        help={"en": "For example ou=people,dc=example,dc=org", "de": "Zum Beispiel ou=people,dc=example,dc=org"},
    ),
    SettingField(
        id="user_filter",
        labels={"en": "Filter for a user", "de": "Filter für einen Benutzer"},
        default="(&(objectClass=person)(uid={username}))",
        help={
            "en": "For Active Directory: (&(objectClass=user)(sAMAccountName={username}))",
            "de": "Für Active Directory: (&(objectClass=user)(sAMAccountName={username}))",
        },
    ),
    SettingField(
        id="username",
        labels={"en": "Attribute with the user name", "de": "Attribut mit dem Benutzernamen"},
        default="uid",
    ),
    SettingField(id="name", labels={"en": "Attribute with the name", "de": "Attribut mit dem Namen"}, default="cn"),
    SettingField(
        id="email",
        labels={"en": "Attribute with the email address", "de": "Attribut mit der E-Mail-Adresse"},
        default="mail",
    ),
    SettingField(
        id="group_base",
        labels={"en": "Groups are below", "de": "Gruppen liegen unter"},
        help={
            "en": "Optional. With it, the groups of a user are taken over at each login.",
            "de": "Optional. Damit werden die Gruppen eines Benutzers bei jeder Anmeldung übernommen.",
        },
    ),
    SettingField(
        id="group_filter",
        labels={"en": "Filter for the groups of a user", "de": "Filter für die Gruppen eines Benutzers"},
        default="(member={dn})",
        help={
            "en": "With {dn} or {username}, for example (memberUid={username})",
            "de": "Mit {dn} oder {username}, zum Beispiel (memberUid={username})",
        },
    ),
    SettingField(
        id="group_name",
        labels={"en": "Attribute with the name of a group", "de": "Attribut mit dem Gruppennamen"},
        default="cn",
    ),
]


class Plugin(BasePlugin, LoginProvider):
    """The server side of the plugin. It has no client side."""

    connect = staticmethod(connector)
    """Tests replace it"""

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """Address and structure of the server."""
        self._settings = PluginSettings(
            self.context.plugin_id, self.context.settings, FIELDS, validate=_validate, check=self._check
        )
        return self._settings

    @provides(LoginProvider)
    def login_provider(self) -> LoginProvider:
        """The core asks it for users who have no password in Bibliograph."""
        return self

    @on_start
    def register_password(self) -> None:
        """The password of the user who searches."""
        self.context.secrets.register(
            SecretService(
                PASSWORD,
                {"en": "LDAP"},
                SecretScope.INSTALLATION,
                description={
                    "en": "Password of the user who searches for others on the LDAP server.",
                    "de": "Passwort des Benutzers, der auf dem LDAP-Server nach anderen sucht.",
                },
            )
        )

    def authenticate(self, username: str, password: str) -> ExternalUser | None:
        """Ask the server whether the password is right."""
        directory = self._directory()
        if directory is None:
            return None
        try:
            return directory.authenticate(username, password)
        except LDAPException as error:
            # The message can contain names, but no password
            self.context.logger.warning("LDAP: %s", error)
            raise ServiceUnavailable("The server that checks your password does not answer as expected") from error

    def _check(self) -> str:
        directory = self._directory()
        if directory is None:
            raise InvalidRequest("Please enter the address and where the users are first")
        try:
            number = directory.count_users()
        except LDAPException as error:
            raise ServiceUnavailable(f"The server cannot be used: {error}") from error
        return f"The connection works. The server shows {number} users."

    def _directory(self) -> Directory | None:
        text = self._settings.text
        if not text("address") or not text("base"):
            return None
        names = ("base", "user_filter", "username", "name", "email", "group_base", "group_filter", "group_name")
        options = Options(**{name: text(name) for name in names})
        bind_dn = text("bind_dn")
        password = (self.context.secrets.find(PASSWORD, None) or "") if bind_dn else ""
        return Directory(self.connect(text("address"), self._settings.flag("encrypt")), options, bind_dn, password)


def _validate(values: Mapping[str, JsonValue]) -> None:
    address = str(values["address"]).strip()
    if address and not address.startswith(("ldap://", "ldaps://")):
        raise InvalidRequest("The address has to begin with ldaps:// or ldap://")
    check_filter(str(values["user_filter"]).strip(), USERNAME)
    if str(values["group_base"]).strip():
        check_filter(str(values["group_filter"]).strip(), DN, USERNAME)
