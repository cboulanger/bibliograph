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
    assert session["arrival"] == {"site": "Zotero", "username": "ann", "problem": ""}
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
    success(other.delete(f"{ZOTERO}/own-account"))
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
