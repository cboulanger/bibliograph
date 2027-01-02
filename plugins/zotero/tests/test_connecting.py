"""Users connect libraries in Zotero with their own keys."""

import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from bibliograph.access import Identity, Right
from bibliograph.people import KnownPerson, PeopleDirectory
from bibliograph.testing import PASSWORD, RunningApp
from fastapi.testclient import TestClient
from zotero_replica.testing import FakeZotero

from conftest import StartApp

KEY = "a-key-for-tests"
ZOTERO = "/api/v1/plugins/zotero"
ADMIN = "/api/v1/plugins/access_admin"
SECRET = "/api/v1/secrets/zotero.key"

Json = dict[str, Any]


@pytest.fixture
def zotero() -> Iterator[FakeZotero]:
    with FakeZotero("users/1", "groups/7", "groups/8", key=KEY) as server:
        server.groups = {
            "groups/7": {"name": "History of Law"},
            "groups/8": {"name": "Open", "type": "PublicOpen", "libraryReading": "all"},
        }
        server.libraries["groups/7"].put("items", {"itemType": "book", "title": "One"})
        yield server


@pytest.fixture
def app(start_app: StartApp, zotero: FakeZotero) -> RunningApp:
    app = start_app("access_admin", "folders", "search", "zotero")
    response = app.login("admin").put(f"{ADMIN}/plugin-settings/zotero", json={"endpoint": zotero.endpoint})
    assert response.status_code == 204, response.text
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    """Somebody who may create libraries, without a key."""
    return add_user(app, "ann")


def add_user(app: RunningApp, name: str) -> TestClient:
    user = app.core.access.add_user(name, PASSWORD, name.title())
    app.core.access.update_user(user.id, name.title(), "", False, may_create=True)
    return app.login(name)


def wait_until(check: Callable[[], object], seconds: float = 15) -> None:
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "It takes too long"
        time.sleep(0.02)


def success(response: Any) -> Any:
    assert response.is_success, response.text
    return response.json() if response.content else None


def connect(client: TestClient, address: str = "groups/7", name: str = "History of Law", **more: Any) -> str:
    body = {"address": address, "name": name, "key_source": "owner", **more}
    created: str = success(client.post(f"{ZOTERO}/own-libraries", json=body))["id"]
    return created


def libraries(client: TestClient) -> list[str]:
    return [each["name"] for each in success(client.get("/api/v1/session"))["libraries"]]


def titles(client: TestClient, library: str) -> list[str]:
    found = client.get(f"/api/v1/plugins/references/libraries/{library}/items")
    return [each["title"] for each in found.json()["items"]] if found.is_success else []


def status(client: TestClient, library: str) -> Json:
    found: Json = success(client.get(f"{ZOTERO}/libraries/{library}/status"))
    return found


def test_choose_libraries(app: RunningApp, zotero: FakeZotero, ann: TestClient) -> None:
    assert success(ann.get(f"{ZOTERO}/account"))["state"] == "no_key"
    assert ann.post(f"{ZOTERO}/key", json={"value": "wrong"}).status_code == 403
    assert ann.post(f"{ZOTERO}/key", json={"value": "schlüssel"}).status_code == 400
    assert success(ann.get(f"{ZOTERO}/account"))["state"] == "no_key"

    zotero.group_rights = {"7": {"library": True, "write": True}}
    account = success(ann.post(f"{ZOTERO}/key", json={"value": KEY}))
    assert account["state"] == "ready" and account["username"] == "ann"
    assert account["libraries"] == [
        {"address": "users/1", "name": "ann", "type": "user", "items": 0, "can_edit": True},
        {"address": "groups/7", "name": "History of Law", "type": "private", "items": 1, "can_edit": True},
        {"address": "groups/8", "name": "Open", "type": "public", "items": 0, "can_edit": False},
    ]

    library = connect(ann)
    assert library == "history-of-law"
    wait_until(lambda: titles(ann, library) == ["One"])
    account = success(ann.get(f"{ZOTERO}/account"))
    assert [each["address"] for each in account["libraries"]] == ["users/1", "groups/8"]
    assert account["present"] == [{"name": "History of Law", "shared_by": ""}]

    second = ann.post(f"{ZOTERO}/own-libraries", json={"address": "groups/7", "name": "Again", "key_source": "owner"})
    assert second.status_code == 400 and "already" in second.json()["message"]

    # Somebody else can have a copy of the same library
    ben = add_user(app, "ben")
    success(ben.post(f"{ZOTERO}/key", json={"value": KEY}))
    assert connect(ben) != library

    zotero.failures = [500] * 50  # The background uses some of them
    assert success(ann.get(f"{ZOTERO}/account"))["state"] == "unavailable"
    zotero.failures = []
    zotero.key = "another"
    assert success(ann.get(f"{ZOTERO}/account"))["state"] == "refused"


def test_nothing_remains_of_a_library_that_cannot_be_connected(
    zotero: FakeZotero, app: RunningApp, ann: TestClient
) -> None:
    def refused(**body: Any) -> str:
        response = ann.post(f"{ZOTERO}/own-libraries", json={"name": "New", "key_source": "library", **body})
        assert not response.is_success
        assert libraries(ann) == [] and app.core.libraries.list() == []
        message: str = response.json()["message"]
        return message

    assert "API keys" in refused(address="groups/7", key_source="owner")
    refused(address="nonsense")
    refused(address="groups/7")  # It is not public
    refused(address="groups/7", api_key="wrong")
    refused(address="groups/99", api_key=KEY)
    refused(address="groups/7", api_key=KEY, name=" ")


def test_set_up_by_hand(zotero: FakeZotero, ann: TestClient) -> None:
    connect(ann, key_source="library", api_key=KEY, name="With a key")
    zotero.public = True
    public = connect(ann, "https://www.zotero.org/groups/8/open", "Public", key_source="library", mode="direct")
    assert status(ann, public)["limit"] == "no_key"
    assert success(ann.get("/api/v1/secrets"))[0]["used_by"] == []


def test_only_those_who_may(app: RunningApp) -> None:
    app.core.access.add_user("eve", PASSWORD)
    eve = app.login("eve")
    assert eve.get(f"{ZOTERO}/account").status_code == 403
    assert eve.post(f"{ZOTERO}/key", json={"value": KEY}).status_code == 403
    body = {"address": "groups/7", "name": "New", "key_source": "library", "api_key": KEY}
    assert eve.post(f"{ZOTERO}/own-libraries", json=body).status_code == 403


@pytest.mark.parametrize("mode", ["copy", "direct"])
def test_a_key_applies_to_all_libraries_of_its_owner(
    app: RunningApp, zotero: FakeZotero, ann: TestClient, mode: str
) -> None:
    success(ann.post(f"{ZOTERO}/key", json={"value": KEY}))
    library = connect(ann, mode=mode)
    wait_until(lambda: titles(ann, library) == ["One"])
    [service] = [each for each in success(ann.get("/api/v1/secrets")) if each["id"] == "zotero.key"]
    assert service["used_by"] == ["History of Law"]
    assert KEY not in ann.get(f"{ADMIN}/library-settings").text

    success(ann.delete(SECRET))
    app.settle()
    wait_until(lambda: "API keys" in status(ann, library)["error"])
    assert titles(ann, library) == (["One"] if mode == "copy" else [])
    assert not status(ann, library)["can_edit"]

    zotero.key = "new-key"
    zotero.libraries["groups/7"].put("items", {"itemType": "book", "title": "Two"})
    success(ann.put(SECRET, json={"value": "new-key"}))
    app.settle()
    wait_until(lambda: sorted(titles(ann, library)) == ["One", "Two"])
    wait_until(lambda: status(ann, library)["can_edit"])


def test_share_and_hand_over(app: RunningApp, zotero: FakeZotero, ann: TestClient) -> None:
    success(ann.post(f"{ZOTERO}/key", json={"value": KEY}))
    library = connect(ann)
    people = f"{ADMIN}/libraries/{library}/people"
    ben = add_user(app, "ben")
    assert "Zotero" in success(ann.get(f"{ADMIN}/libraries/{library}/sharing"))["notice"]["en"]
    success(ann.put(people, json={"username": "ben", "role": "manager"}))
    wait_until(lambda: titles(ben, library) == ["One"])

    # Managers cannot choose another library that the key of the owner reaches
    settings = f"{ADMIN}/library-settings/{library}/zotero"
    success(ben.put(settings, json={"minutes": 5}))
    for value in ({"address": "users/1"}, {"key_source": "library"}, {"api_key": "x"}):
        assert ben.put(settings, json=value).status_code == 403

    success(ben.post(f"{ZOTERO}/key", json={"value": KEY}))
    account = success(ben.get(f"{ZOTERO}/account"))
    assert account["present"] == [{"name": "History of Law", "shared_by": "Ann"}]
    success(ben.delete(SECRET))
    refused = ann.put(people, json={"username": "ben", "role": "owner"})
    assert refused.status_code == 400 and "API keys" in refused.json()["message"]
    assert app.core.access.owner(library) == app.core.access.find_user("ann")

    success(ben.put(SECRET, json={"value": KEY}))
    success(ann.put(people, json={"username": "ben", "role": "owner"}))
    success(ann.delete(SECRET))
    app.settle()
    assert status(ben, library)["error"] == ""
    zotero.libraries["groups/7"].put("items", {"itemType": "book", "title": "Two"})
    success(ben.post(f"{ZOTERO}/libraries/{library}/synchronize"))
    wait_until(lambda: sorted(titles(ben, library)) == ["One", "Two"])


def test_the_owner_is_deleted(app: RunningApp, ann: TestClient) -> None:
    success(ann.post(f"{ZOTERO}/key", json={"value": KEY}))
    library = connect(ann)
    ben_id = app.core.access.add_user("ben", PASSWORD).id
    app.core.access.share(library, ben_id, Right.VIEW)
    ben = app.login("ben")
    wait_until(lambda: titles(ben, library) == ["One"])
    app.core.access.delete_user(app.core.access.find_user("ann").id)
    app.settle()
    wait_until(lambda: "API keys" in status(ben, library)["error"])
    assert titles(ben, library) == ["One"]


def test_a_key_of_somebody_else_opens_no_other_library(app: RunningApp, ann: TestClient) -> None:
    library = connect(ann, key_source="library", api_key=KEY, mode="direct")
    ben = add_user(app, "ben")
    success(ann.put(f"{ADMIN}/libraries/{library}/people", json={"username": "ben", "role": "owner"}))
    settings = f"{ADMIN}/library-settings/{library}/zotero"
    assert ben.put(settings, json={"address": "users/1"}).status_code == 400
    success(ben.put(settings, json={"address": "users/1", "api_key": KEY}))


def test_profiles(app: RunningApp, zotero: FakeZotero, ann: TestClient) -> None:
    """The knowledge graph names users by their profile at Zotero."""
    user = app.core.access.find_user("ann").id
    [directory] = [service for _, service in app.core.services.all(PeopleDirectory)]
    assert directory.describe([user]) == {}
    zotero.username = "Ann O’Neill"
    success(ann.post(f"{ZOTERO}/key", json={"value": KEY}))
    assert directory.describe([user, "other"]) == {
        user: KnownPerson("Ann O’Neill", "https://www.zotero.org/ann_oneill", user)
    }
    # The same person, as groups name them
    assert directory.describe(["zotero:1", "zotero:2"]).keys() == {"zotero:1"}
    assert directory.describe(["zotero:1"])["zotero:1"].user == user
    # In the window with all keys
    success(ann.delete(SECRET))
    wait_until(lambda: directory.describe([user]) == {})
    success(ann.put(SECRET, json={"value": KEY}))
    wait_until(lambda: user in directory.describe([user]))
    # The account with which the user signs in comes first
    app.core.access.connect(app.core.access.find_user("ann"), "zotero", Identity("1", "Ann Two"))
    assert directory.describe([user])[user].address == "https://www.zotero.org/ann_two"
