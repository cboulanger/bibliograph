"""The registration at Zotero, and keys that users get there without copying them."""

import time
from collections.abc import Iterator
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from bibliograph.access import User
from bibliograph.testing import PASSWORD, RunningApp
from fastapi.testclient import TestClient
from zotero_replica.testing import FakeZotero

from conftest import StartApp

ZOTERO = "/api/v1/plugins/zotero"
ADMIN = "/api/v1/plugins/access_admin"
ADDRESS = "http://localhost:1234"
REGISTRATION = {"address": f"{ADDRESS}/", "client_key": "client-key", "client_secret": "client-secret"}

Json = dict[str, Any]


@pytest.fixture
def zotero() -> Iterator[FakeZotero]:
    with FakeZotero("users/1", "groups/7") as server:
        yield server


@pytest.fixture
def app(start_app: StartApp, zotero: FakeZotero) -> RunningApp:
    app = start_app("access_admin", "folders", "search", "zotero")
    settings = {"endpoint": zotero.endpoint, "website": zotero.endpoint}
    success(app.login("admin").put(f"{ADMIN}/plugin-settings/zotero", json=settings))
    return app


@pytest.fixture
def admin(app: RunningApp) -> TestClient:
    client = app.login("admin")
    success(client.put(f"{ZOTERO}/registration", json=REGISTRATION))
    return client


@pytest.fixture
def ann(app: RunningApp, admin: TestClient) -> TestClient:
    user = app.core.access.add_user("ann", PASSWORD, "Ann")
    app.core.access.update_user(user.id, "Ann", "", False, may_create=True)
    return app.login("ann")


def success(response: Any) -> Any:
    assert response.is_success, response.text
    return response.json() if response.content else None


def begin(client: TestClient, **rights: Any) -> Json:
    started: Json = success(client.post(f"{ZOTERO}/key-requests", json=rights))
    return started


def return_address(started: Json) -> str:
    """What the user does at Zotero. Returns the path to which Zotero leads back."""
    answer = httpx2.get(f"{started['address']}&save=1", follow_redirects=False)
    target = urlsplit(answer.headers["Location"])
    assert f"{target.scheme}://{target.netloc}" == ADDRESS
    return f"{target.path}?{target.query}"


def come_back(client: TestClient, started: Json) -> Any:
    """The cookie of the session does not arrive with a request that Zotero has started."""
    cookies = {name: value for name, value in client.cookies.items() if name.startswith("bibliograph_zotero_")}
    header = "; ".join(f"{name}={value}" for name, value in cookies.items())
    return TestClient(client.app).get(return_address(started), headers={"Cookie": header})


def progress(client: TestClient, started: Json) -> Json:
    found: Json = success(client.get(f"{ZOTERO}/requests/{started['id']}"))
    return found


def get_key(client: TestClient, **rights: Any) -> Json:
    started = begin(client, **rights)
    come_back(client, started)
    return progress(client, started)


def user_named(app: RunningApp, name: str) -> User:
    return app.core.access.find_user(name)


def stored_key(app: RunningApp, name: str = "ann") -> str:
    return app.core.secrets.get("zotero.key", user_named(app, name))


def test_register(app: RunningApp, zotero: FakeZotero) -> None:
    admin = app.login("admin")
    path = f"{ZOTERO}/registration"
    assert not success(admin.get(path))["has_secret"]
    for wrong in (
        {"address": "http://example.org"},
        {"address": "https://example.org/?a=b"},
        {"address": "https://a@example.org"},
        {"address": "https://[example"},
        {"address": "javascript:alert(1)"},
        {"client_key": " "},
        {"client_secret": ""},
    ):
        assert admin.put(path, json={**REGISTRATION, **wrong}).status_code == 400, wrong
    assert admin.post(f"{path}/trial").status_code == 400
    found = success(admin.put(path, json=REGISTRATION))
    assert found["address"] == ADDRESS and found["has_secret"]
    assert "client-secret" not in admin.get(path).text
    success(admin.put(path, json={**REGISTRATION, "client_secret": ""}))

    started = success(admin.post(f"{path}/trial"))
    assert parse_qs(urlsplit(started["address"]).query)["identity"] == ["1"]
    assert progress(admin, started)["state"] == "waiting"
    page = come_back(admin, started)
    assert page.status_code == 200 and "window.close()" in page.text
    found = progress(admin, started)
    assert (found["state"], found["username"], found["user_id"]) == ("done", "ann", 1)
    assert zotero.new_keys == {}

    # A trial shows what is wrong
    success(admin.put(path, json={**REGISTRATION, "client_secret": "wrong"}))
    refused = admin.post(f"{path}/trial")
    assert refused.status_code == 403 and "secret" in refused.json()["message"]
    success(admin.delete(path))
    assert not success(admin.get(path))["client_key"]


def test_only_administrators_register(ann: TestClient) -> None:
    assert ann.get(f"{ZOTERO}/registration").status_code == 403
    assert ann.put(f"{ZOTERO}/registration", json=REGISTRATION).status_code == 403
    assert ann.delete(f"{ZOTERO}/registration").status_code == 403
    assert ann.post(f"{ZOTERO}/registration/trial").status_code == 403


def test_get_a_key(app: RunningApp, zotero: FakeZotero, ann: TestClient) -> None:
    account = success(ann.get(f"{ZOTERO}/account"))
    assert account["state"] == "no_key" and account["can_request_key"]
    started = begin(ann, library="read", groups="read", notes=False)
    query = parse_qs(urlsplit(started["address"]).query)
    assert query["name"] == ["Bibliograph (localhost:1234)"]
    assert [query[name] for name in ("library_access", "write_access", "notes_access", "all_groups")] == [
        ["1"],
        ["0"],
        ["0"],
        ["read"],
    ]
    page = come_back(ann, started)
    [key] = zotero.new_keys
    assert key not in page.text
    assert page.headers["cache-control"] == "no-store"
    found = ann.get(f"{ZOTERO}/requests/{started['id']}")
    assert found.json()["state"] == "done" and key not in found.text
    assert stored_key(app) == key
    account = success(ann.get(f"{ZOTERO}/account"))
    assert [each["can_edit"] for each in account["libraries"]] == [False, False]

    # The next key replaces it, also at Zotero
    get_key(ann)
    assert list(zotero.new_keys) == [stored_key(app)] and key not in zotero.new_keys

    # A key that the user has made stays there
    success(ann.post(f"{ZOTERO}/key", json={"value": zotero.key}))
    assert zotero.new_keys == {}
    get_key(ann)
    assert zotero.key == "secret-key" and len(zotero.new_keys) == 1


def test_each_answer_counts_once_and_in_the_same_browser(
    app: RunningApp, zotero: FakeZotero, ann: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = begin(ann)
    address = return_address(started)
    other = TestClient(app.app)
    assert other.get(address).status_code == 400
    assert other.get("/zotero/callback").status_code == 400
    assert other.get("/zotero/callback", headers={"Accept-Language": "de-DE"}).text.count("Browser") == 1
    assert progress(ann, started)["state"] == "waiting"
    assert app.login("admin").get(f"{ZOTERO}/requests/{started['id']}").status_code == 404
    assert come_back(ann, started).status_code == 200

    # Nothing happens after the user has stopped waiting, or after ten minutes
    key = stored_key(app)
    started = begin(ann)
    success(ann.delete(f"{ZOTERO}/requests/{started['id']}"))
    success(ann.delete(f"{ZOTERO}/requests/{started['id']}"))
    assert come_back(ann, started).status_code == 400
    started = begin(ann)
    later = time.monotonic() + 601
    monkeypatch.setattr("time.monotonic", lambda: later)
    assert come_back(ann, started).status_code == 400
    assert stored_key(app) == key


def test_another_address_than_the_registered_one(ann: TestClient) -> None:
    answer = ann.post(f"{ZOTERO}/key-requests", json={}, headers={"Origin": "http://127.0.0.1:1234"})
    assert answer.status_code == 400 and ADDRESS in answer.json()["message"]
    success(ann.post(f"{ZOTERO}/key-requests", json={}, headers={"Origin": ADDRESS}))


def test_a_key_with_which_libraries_stop_working(app: RunningApp, zotero: FakeZotero, ann: TestClient) -> None:
    get_key(ann)
    first = stored_key(app)
    library = {"address": "groups/7", "name": "Group", "key_source": "owner"}
    success(ann.post(f"{ZOTERO}/own-libraries", json=library))
    zotero.user_id, zotero.username = 2, "ben"

    started = begin(ann)
    come_back(ann, started)
    found = progress(ann, started)
    assert (found["state"], found["username"], found["libraries"]) == ("question", "ben", ["Group"])
    assert stored_key(app) == first and len(zotero.new_keys) == 2
    # Nobody needs the new key if the user does not want it
    success(ann.delete(f"{ZOTERO}/requests/{started['id']}"))
    assert list(zotero.new_keys) == [first]

    started = begin(ann)
    come_back(ann, started)
    assert success(ann.post(f"{ZOTERO}/requests/{started['id']}/accept"))["state"] == "done"
    assert list(zotero.new_keys) == [stored_key(app)] and stored_key(app) != first
    assert ann.post(f"{ZOTERO}/requests/{started['id']}/accept").status_code == 400


def test_who_may_not_create_libraries_gets_no_key(app: RunningApp, zotero: FakeZotero, ann: TestClient) -> None:
    started = begin(ann)
    user = user_named(app, "ann")
    app.core.access.update_user(user.id, "Ann", "", False, may_create=False)
    assert ann.post(f"{ZOTERO}/key-requests", json={}).status_code == 403
    page = come_back(ann, started)
    assert page.status_code == 400 and "window.close" not in page.text
    assert progress(ann, started)["state"] == "failed"
    assert zotero.new_keys == {}
