"""Users sign in with Zotero. They are users of Bibliograph, whose accounts are connected once."""

from collections.abc import Iterator
from typing import Any
from urllib.parse import urlsplit

import httpx2
import pytest
from bibliograph.testing import PASSWORD, RunningApp
from fastapi.testclient import TestClient
from zotero_replica.testing import FakeZotero

from conftest import StartApp

SESSION = "/api/v1/session"
ZOTERO = "/api/v1/plugins/zotero"
REGISTRATION = {"address": "http://localhost:1234", "client_key": "client-key", "client_secret": "client-secret"}


@pytest.fixture
def zotero() -> Iterator[FakeZotero]:
    with FakeZotero("users/1") as server:
        yield server


@pytest.fixture
def app(start_app: StartApp, zotero: FakeZotero) -> RunningApp:
    app = start_app("access_admin", "folders", "search", "zotero")
    admin = app.login("admin")
    settings = {"endpoint": zotero.endpoint, "website": zotero.endpoint}
    success(admin.put("/api/v1/plugins/access_admin/plugin-settings/zotero", json=settings))
    success(admin.put(f"{ZOTERO}/registration", json=REGISTRATION))
    app.core.access.add_user("ann", PASSWORD, "Ann")
    return app


@pytest.fixture
def visitor(app: RunningApp) -> TestClient:
    return TestClient(app.app)


def success(response: Any) -> Any:
    assert response.is_success, response.text
    return response.json() if response.content else None


def come_back(client: TestClient, address: str) -> Any:
    """Approve at Zotero and return, without following the last redirection."""
    target = urlsplit(httpx2.get(f"{address}&save=1", follow_redirects=False).headers["Location"])
    return client.get(f"{target.path}?{target.query}", follow_redirects=False)


def sign_in(client: TestClient, back: str = "") -> Any:
    """Returns what the client learns about the session afterwards."""
    started = success(client.post(f"{SESSION}/external/zotero", json={"back": back}))
    answer = come_back(client, started["address"])
    assert answer.status_code == 303 and answer.headers["location"] == f"../{back}"
    return success(client.get(SESSION))


def enter_password(client: TestClient, username: str = "ann", password: str = PASSWORD) -> Any:
    return client.post(SESSION, json={"username": username, "password": password, "connect": True})


def test_connect_once_and_sign_in(app: RunningApp, zotero: FakeZotero, visitor: TestClient) -> None:
    assert success(visitor.get(SESSION))["login_ways"] == [{"id": "zotero", "name": "Zotero"}]
    # The user has the same name in Bibliograph, which means nothing
    session = sign_in(visitor, "#library=books&item=1")
    assert session["user"] is None
    assert session["arrival"] == {
        "site": "Zotero",
        "username": "ann",
        "problem": "",
        "new_users": "refused",
        "is_waiting": False,
    }
    assert success(TestClient(app.app).get(SESSION))["arrival"] is None

    assert enter_password(visitor, password="wrong").status_code == 401
    assert success(enter_password(visitor))["user"]["username"] == "ann"
    assert zotero.new_keys == {}
    found = success(visitor.get(f"{ZOTERO}/own-account"))
    assert found["sign_in"] == "possible" and found["connected"]["username"] == "ann" and not found["has_key"]

    # From now on, Zotero is enough, also with another name there
    zotero.username = "new-name"
    other = TestClient(app.app)
    session = sign_in(other)
    assert session["user"]["username"] == "ann" and session["arrival"] is None
    assert success(other.get(f"{ZOTERO}/own-account"))["connected"]["username"] == "new-name"

    # After disconnecting, the password is necessary again
    success(other.post(f"{ZOTERO}/own-account/disconnect", json={}))
    assert sign_in(TestClient(app.app))["user"] is None
    app.login("ann")


def test_back_to_the_login_page(visitor: TestClient) -> None:
    assert sign_in(visitor)["arrival"]
    success(visitor.delete(f"{SESSION}/external"))
    assert success(visitor.get(SESSION))["arrival"] is None
    assert enter_password(visitor).status_code == 400
    assert success(visitor.get(SESSION))["user"] is None


def test_who_cannot_sign_in(app: RunningApp, zotero: FakeZotero, visitor: TestClient) -> None:
    sign_in(visitor)
    refused = enter_password(visitor, "admin")
    assert refused.status_code == 403 and "password" in refused.json()["message"]
    assert success(visitor.get(SESSION))["user"] is None
    success(enter_password(visitor))

    access = app.core.access
    ann = access.find_user("ann")
    access.update_user(ann.id, "Ann", "", is_admin=True)
    session = sign_in(TestClient(app.app))
    assert session["user"] is None and "Administrators" in session["arrival"]["problem"]
    access.update_user(ann.id, "Ann", "", is_admin=False)
    access.deactivate_user(ann.id)
    session = sign_in(TestClient(app.app))
    assert session["user"] is None and "locked" in session["arrival"]["problem"]
    access.activate_user(ann.id)

    # Each account at Zotero belongs to one user
    access.add_user("ben", PASSWORD, "Ben")
    ben = app.login("ben")
    started = success(ben.post(f"{ZOTERO}/own-account/request"))
    assert come_back(ben, started["address"]).status_code == 400
    assert "Another user" in success(ben.get(f"{ZOTERO}/requests/{started['id']}"))["message"]
    zotero.user_id = 2
    started = success(ben.post(f"{ZOTERO}/own-account/request"))
    assert come_back(ben, started["address"]).status_code == 200
    assert success(ben.get(f"{ZOTERO}/own-account"))["connected"]["user_id"] == "2"
    assert sign_in(TestClient(app.app))["user"]["username"] == "ben"


def test_an_administrator_closes_it(app: RunningApp, visitor: TestClient) -> None:
    started = success(visitor.post(f"{SESSION}/external/zotero", json={}))
    admin = app.login("admin")
    assert success(admin.get(f"{ZOTERO}/own-account"))["sign_in"] == "refused"
    success(admin.put(f"{ZOTERO}/registration", json={**REGISTRATION, "sign_in": "nobody"}))
    assert come_back(visitor, started["address"]).status_code == 303
    session = success(visitor.get(SESSION))
    assert session["login_ways"] == [] and session["arrival"]["problem"]
    assert visitor.post(f"{SESSION}/external/zotero", json={}).status_code == 404
    assert visitor.post(f"{SESSION}/external/nothing", json={}).status_code == 404
    success(admin.put(f"{ZOTERO}/registration", json=REGISTRATION))
    success(admin.delete(f"{ZOTERO}/registration"))
    assert success(visitor.get(SESSION))["login_ways"] == []


def test_only_places_in_the_application(visitor: TestClient) -> None:
    for back in ("https://example.org", "/x", "#a\r\nSet-Cookie: x=y"):
        assert visitor.post(f"{SESSION}/external/zotero", json={"back": back}).status_code == 400


def test_zotero_does_not_answer(zotero: FakeZotero, visitor: TestClient) -> None:
    zotero.failures = [500]
    assert visitor.post(f"{SESSION}/external/zotero", json={}).status_code == 502
    started = success(visitor.post(f"{SESSION}/external/zotero", json={}))
    target = urlsplit(httpx2.get(f"{started['address']}&save=1", follow_redirects=False).headers["Location"])
    zotero.failures = [500]
    assert visitor.get(f"{target.path}?{target.query}", follow_redirects=False).status_code == 303
    assert "cannot be reached" in success(visitor.get(SESSION))["arrival"]["problem"]


def allow_new_users(app: RunningApp, sign_in: str) -> TestClient:
    admin = app.login("admin")
    success(admin.put(f"{ZOTERO}/registration", json={**REGISTRATION, "sign_in": sign_in}))
    return admin


def create_account(client: TestClient, **values: str) -> Any:
    return client.post(f"{SESSION}/account", json={"username": "newton", "name": "Isaac Newton", **values})


def test_new_users_at_once(app: RunningApp, zotero: FakeZotero, visitor: TestClient) -> None:
    sign_in(visitor)
    assert create_account(visitor).status_code == 403
    allow_new_users(app, "everybody")
    assert success(visitor.get(SESSION))["arrival"]["new_users"] == "at_once"
    assert create_account(visitor, username="ANN").status_code == 409
    assert create_account(visitor, username=" ").status_code == 400
    assert create_account(visitor, username="a\u202eb").status_code == 400
    session = success(create_account(visitor, email="newton@example.org"))
    assert session["user"]["name"] == "Isaac Newton" and not session["user"]["is_admin"]
    assert session["libraries"] == [] and not session["user"]["may_create"]
    assert create_account(visitor, username="other").status_code == 400

    # A normal account, which Zotero does not change any more
    zotero.username = "other"
    other = TestClient(app.app)
    assert sign_in(other)["user"]["username"] == "newton"
    password = "/api/v1/plugins/access_admin/own-password"
    assert success(other.get(password)) == {"state": "missing"}
    assert success(other.get(f"{ZOTERO}/own-account"))["has_password"] is False
    assert other.post(f"{ZOTERO}/own-account/disconnect", json={}).status_code == 400
    assert other.post(f"{ZOTERO}/own-account/disconnect", json={"password": "short"}).status_code == 400
    assert app.app and TestClient(app.app).post(SESSION, json={"username": "newton", "password": ""}).status_code == 401
    success(other.post(f"{ZOTERO}/own-account/disconnect", json={"password": PASSWORD}))
    assert success(other.get(SESSION))["user"]["username"] == "newton"
    assert success(other.get(password)) == {"state": "stored"}
    assert other.post(f"{ZOTERO}/own-account/disconnect", json={"password": "another password"}).status_code == 400
    app.login("newton")


def test_new_users_after_approval(app: RunningApp, zotero: FakeZotero, visitor: TestClient) -> None:
    admin = allow_new_users(app, "after_approval")
    access_admin = "/api/v1/plugins/access_admin"
    sign_in(visitor)
    session = success(create_account(visitor))
    assert session["user"] is None and session["arrival"]["is_waiting"]
    assert success(visitor.get(SESSION))["arrival"]["is_waiting"]
    # Nothing else can be done with what Zotero has said
    assert create_account(visitor, username="other").status_code == 400
    assert enter_password(visitor).status_code == 400
    assert sign_in(TestClient(app.app))["arrival"]["is_waiting"]

    def newton() -> Any:
        users = success(admin.get(f"{access_admin}/overview"))["users"]
        return next(user for user in users if user["username"] == "newton")

    found = newton()
    assert found["is_waiting"] and not found["is_active"] and found["provider"] is None
    approval = f"{access_admin}/users/{found['id']}/approval"
    assert app.login("ann").put(approval, json={"is_approved": True}).status_code == 403
    success(admin.put(approval, json={"is_approved": True}))
    assert admin.put(approval, json={"is_approved": False}).status_code == 400
    assert not newton()["is_waiting"]
    assert sign_in(TestClient(app.app))["user"]["username"] == "newton"

    zotero.user_id = 2
    other = TestClient(app.app)
    sign_in(other)
    success(create_account(other, username="leibniz"))
    leibniz = next(each for each in app.core.access.accounts() if each.is_waiting).user.id
    success(admin.put(f"{access_admin}/users/{leibniz}/approval", json={"is_approved": False}))
    session = sign_in(TestClient(app.app))
    assert "locked" in session["arrival"]["problem"] and not session["arrival"]["is_waiting"]


def test_limits_for_new_users(app: RunningApp, zotero: FakeZotero, monkeypatch: pytest.MonkeyPatch) -> None:
    allow_new_users(app, "after_approval")
    monkeypatch.setattr("bibliograph.external_login.NEW_USERS_PER_HOUR", 2)
    monkeypatch.setattr("bibliograph.access.MAX_WAITING", 1)
    for number, status in ((1, 200), (2, 429), (3, 429)):
        zotero.user_id = number
        client = TestClient(app.app)
        sign_in(client)
        response = create_account(client, username=f"user{number}")
        assert response.status_code == status
    assert "network" in response.json()["message"]
