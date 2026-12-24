"""Asks an LDAP server."""

import ssl
from collections.abc import Callable
from dataclasses import dataclass

from bibliograph.plugin_api import ExternalUser, InvalidRequest
from ldap3 import AUTO_BIND_NO_TLS, AUTO_BIND_TLS_BEFORE_BIND, SUBTREE, Connection, Server, Tls
from ldap3.core.exceptions import LDAPBindError, LDAPInvalidCredentialsResult
from ldap3.utils.conv import escape_filter_chars

TIMEOUT = 10
USERNAME = "{username}"
DN = "{dn}"

Connect = Callable[[str, str], Connection]
"""Returns a connection of the user with a distinguished name and a password, or of nobody if both are empty.

Raises `LDAPBindError` or `LDAPInvalidCredentialsResult` if the password is wrong.
"""


@dataclass(frozen=True)
class Options:
    """Where users and groups are."""

    base: str
    """Distinguished name below which the users are"""
    user_filter: str
    """Finds a user, with the placeholder `{username}`"""
    username: str
    name: str
    email: str
    """Attributes of a user"""
    group_base: str = ""
    """Distinguished name below which the groups are. Without it, groups are ignored"""
    group_filter: str = ""
    """Finds the groups of a user, with the placeholders `{dn}` and `{username}`"""
    group_name: str = "cn"
    """Attribute of a group"""


def connector(address: str, encrypt: bool) -> Connect:
    """Connects with a server.

    Args:
        address: `ldaps://…` or `ldap://…`
        encrypt: Switch to an encrypted connection with StartTLS if the address begins with `ldap://`
    """
    tls = Tls(validate=ssl.CERT_REQUIRED)
    server = Server(address, tls=tls, connect_timeout=TIMEOUT, get_info="NO_INFO")
    start_tls = encrypt and not server.ssl

    def connect(user: str, password: str) -> Connection:
        return Connection(
            server,
            user=user or None,
            password=password or None,
            auto_bind=AUTO_BIND_TLS_BEFORE_BIND if start_tls else AUTO_BIND_NO_TLS,
            receive_timeout=TIMEOUT,
            read_only=True,
        )

    return connect


class Directory:
    """The users of a server. All methods block and raise `LDAPException`."""

    def __init__(self, connect: Connect, options: Options, bind_dn: str, bind_password: str):
        """
        Args:
            connect: See `connector`
            options: Where users and groups are
            bind_dn: Who searches for users. Empty: nobody, if the server allows that
            bind_password: Password of `bind_dn`
        """
        self._connect = connect
        self._options = options
        self._bind_dn = bind_dn
        self._bind_password = bind_password

    def authenticate(self, username: str, password: str) -> ExternalUser | None:
        """The user if the password is right."""
        # Servers treat a login without a password as anonymous, and it succeeds
        if not username or not password:
            return None
        options = self._options
        with self._connect(self._bind_dn, self._bind_password) as connection:
            users = self._search(
                connection,
                options.base,
                options.user_filter.replace(USERNAME, escape_filter_chars(username)),
                [options.username, options.name, options.email],
            )
            # With several, it is not clear who is meant
            if len(users) != 1:
                return None
            [(dn, attributes)] = users
            try:
                self._connect(dn, password).unbind()
            except (LDAPBindError, LDAPInvalidCredentialsResult):
                return None
            name = attributes[options.username] or username
            return ExternalUser(
                username=name,
                name=attributes[options.name] or name,
                email=attributes[options.email],
                groups=self._groups(connection, dn, name),
            )

    def count_users(self) -> int:
        """How many users the server shows, up to its limit."""
        options = self._options
        with self._connect(self._bind_dn, self._bind_password) as connection:
            return len(
                self._search(connection, options.base, options.user_filter.replace(USERNAME, "*"), [options.username])
            )

    def _groups(self, connection: Connection, dn: str, username: str) -> list[str]:
        options = self._options
        if not options.group_base or not options.group_filter:
            return []
        condition = options.group_filter.replace(DN, escape_filter_chars(dn)).replace(
            USERNAME, escape_filter_chars(username)
        )
        groups = self._search(connection, options.group_base, condition, [options.group_name])
        return sorted({attributes[options.group_name] for _, attributes in groups} - {""})

    @staticmethod
    def _search(
        connection: Connection, base: str, condition: str, attributes: list[str]
    ) -> list[tuple[str, dict[str, str]]]:
        """Entries with the first value of each attribute, or an empty text."""
        connection.search(base, condition, search_scope=SUBTREE, attributes=[name for name in attributes if name])
        found = []
        for entry in connection.response or []:
            if entry.get("type") != "searchResEntry":
                continue
            values: dict[str, str] = {"": ""}
            present = {name.casefold(): value for name, value in entry["attributes"].items()}
            for name in attributes:
                value = present.get(name.casefold())
                first = (value[0] if value else "") if isinstance(value, list) else value
                values[name] = str(first or "").strip()
            found.append((entry["dn"], values))
        return found


def check_filter(text: str, *placeholders: str) -> None:
    """Refuse filters that cannot work.

    Raises:
        InvalidRequest: With a message for the administrator
    """
    if not (text.startswith("(") and text.endswith(")") and text.count("(") == text.count(")")):
        raise InvalidRequest(f"A filter needs brackets around it: {text}")
    if not any(placeholder in text for placeholder in placeholders):
        raise InvalidRequest(f"The filter needs the placeholder {' or '.join(placeholders)}: {text}")
