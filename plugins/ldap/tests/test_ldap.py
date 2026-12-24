from collections.abc import Callable
from typing import Any

import pytest
from bibliograph.access import LoginProvider
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient
from ldap3 import MOCK_SYNC, OFFLINE_SLAPD_2_4, Connection, Server
from ldap3.core.exceptions import LDAPSocketOpenError

from conftest import StartApp

ADMIN = "/api/v1/plugins/access_admin"
SEARCHER = "cn=search,dc=example,dc=org"
SETTINGS: dict[str, Any] = {
    "address": "ldaps://ldap.example.org",
    "base": "ou=people,dc=example,dc=org",
    "bind_dn": SEARCHER,
    "group_base": "ou=groups,dc=example,dc=org",
}
ENTRIES: dict[str, dict[str, Any]] = {
    SEARCHER: {"objectClass": "person", "sn": "search", "userPassword": "search password"},
    "uid=jane,ou=people,dc=example,dc=org": {
        "objectClass": ["person", "inetOrgPerson"],
        "uid": "jane",
        "cn": "Jane Smith",
        "sn": "Smith",
        "mail": ["jane@example.org", "smith@example.org"],
        "userPassword": "right password",
    },
    "uid=john,ou=people,dc=example,dc=org": {
        "objectClass": ["person", "inetOrgPerson"],
        "uid": "john",
        "sn": "x",
        "userPassword": "other password",
    },
    "cn=Historians,ou=groups,dc=example,dc=org": {
        "objectClass": "groupOfNames",
        "cn": "Historians",
        "member": "uid=jane,ou=people,dc=example,dc=org",
    },
    "cn=Others,ou=groups,dc=example,dc=org": {
        "objectClass": "groupOfNames",
        "cn": "Others",
        "member": "uid=john,ou=people,dc=example,dc=org",
    },
}


def simulated(address: str, encrypt: bool) -> Callable[[str, str], Connection]:
    """Connects with a server that exists only in memory."""

    def connect(user: str, password: str) -> Connection:
        server = Server("simulated", get_info=OFFLINE_SLAPD_2_4)  # type: ignore[arg-type]
        connection = Connection(server, user=user, password=password, client_strategy=MOCK_SYNC, raise_exceptions=True)
        for dn, attributes in ENTRIES.items():
            connection.strategy.add_entry(dn, attributes)
        connection.bind()
        return connection

    return connect


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    app = start_app("ldap")
    [(_, provider)] = app.core.services.all(LoginProvider)
    # The plugin is the provider
    vars(provider)["connect"] = simulated
    admin = app.login("admin")
    assert admin.put(f"{ADMIN}/plugin-settings/ldap", json=SETTINGS).status_code == 204
    assert admin.put("/api/v1/secrets/ldap.password", json={"value": "search password"}).status_code == 204
    return app


def login(app: RunningApp, username: str, password: str) -> int:
    client = TestClient(app.app)
    status: int = client.post("/api/v1/session", json={"username": username, "password": password}).status_code
    return status


def test_login(app: RunningApp) -> None:
    assert login(app, "jane", "right password") == 200
    user = app.core.access.find_user("jane")
    # The first value counts
    assert (user.name, user.email, user.is_admin) == ("Jane Smith", "jane@example.org", False)
    assert [group.name for group in app.core.access.groups(user)] == ["Historians"]
    assert login(app, "john", "other password") == 200
    assert app.core.access.find_user("john").name == "john"
    # Those who have a password in Bibliograph still log in
    app.login("admin")


def test_wrong_passwords_and_names(app: RunningApp) -> None:
    for username, password in (
        ("jane", "other password"),
        ("jane", ""),
        ("nobody", "right password"),
        ("*", "right password"),
        ("j*", "right password"),
        ("jane)(uid=*", "right password"),
    ):
        assert login(app, username, password) in (401, 422), username
    assert [user.username for user in app.core.access.users()] == ["admin"]


def test_check(app: RunningApp) -> None:
    admin = app.login("admin")
    answer = admin.post(f"{ADMIN}/plugin-settings/ldap/check").json()
    assert "2 users" in answer["message"]
    admin.delete("/api/v1/secrets/ldap.password")
    response = admin.post(f"{ADMIN}/plugin-settings/ldap/check")
    assert response.status_code == 502, response.text


def test_server_that_does_not_answer(app: RunningApp) -> None:
    def refuse(user: str, password: str) -> Connection:
        raise LDAPSocketOpenError("no route to host")

    [(_, provider)] = app.core.services.all(LoginProvider)
    vars(provider)["connect"] = lambda address, encrypt: refuse
    assert login(app, "jane", "right password") == 502
    app.login("admin")


def test_settings(app: RunningApp) -> None:
    admin = app.login("admin")
    for wrong in (
        {"address": "https://example.org"},
        {"user_filter": "uid={username}"},
        {"user_filter": "(uid=jane)"},
        {"group_filter": "(member=x)"},
    ):
        assert admin.put(f"{ADMIN}/plugin-settings/ldap", json=wrong).status_code == 400, wrong
    # Without an address, the plugin does nothing
    assert admin.put(f"{ADMIN}/plugin-settings/ldap", json={"address": ""}).status_code == 204
    assert login(app, "jane", "right password") == 401
    assert admin.post(f"{ADMIN}/plugin-settings/ldap/check").status_code == 400
