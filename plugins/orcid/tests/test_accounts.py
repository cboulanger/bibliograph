"""Users connect their account with their ORCID iD."""

from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from bibliograph.access import Right
from bibliograph.testing import PASSWORD, RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

ACCOUNT = "/api/v1/plugins/orcid/account"
VISITS = "/api/v1/plugins/orcid/visits"
SETTINGS = "/api/v1/plugins/access_admin/plugin-settings/orcid"
ADDRESS = "http://localhost:1234"
REGISTRATION = {"address": f"{ADDRESS}/", "client_id": "APP-1", "site": "orcid"}
JOSIAH = {"access_token": "token", "orcid": "0000-0002-1825-0097", "name": "Josiah Carberry"}

Json = dict[str, Any]


class Orcid:
    """Answers like ORCID, which knows one code."""

    def __init__(self) -> None:
        self.who: Json = JOSIAH
        self.forms: list[dict[str, str]] = []
        self.sites: list[str] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.path != "/oauth/token":
            return httpx2.Response(404)
        form = {name: values[0] for name, values in parse_qs(request.content.decode()).items()}
        self.forms.append(form)
        self.sites.append(request.url.host)
        if form["client_secret"] != "secret":
            return httpx2.Response(401, json={"error": "invalid_client"})
        if form["grant_type"] == "authorization_code" and form["code"] != "right":
            return httpx2.Response(400, json={"error": "invalid_grant"})
        return httpx2.Response(200, json=self.who)


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    return start_app()


@pytest.fixture
def orcid(app: RunningApp) -> Orcid:
    orcid = Orcid()
    app.core.web.answer_with(orcid)
    return orcid


@pytest.fixture
def admin(app: RunningApp, orcid: Orcid) -> TestClient:
    admin = app.login("admin")
    success(admin.put(SETTINGS, json=REGISTRATION))
    app.core.secrets.set("orcid.client_secret", app.core.access.find_user("admin"), "secret")
    return admin


@pytest.fixture
def add_user(app: RunningApp, admin: TestClient) -> Callable[[str], TestClient]:
    def add(name: str) -> TestClient:
        app.core.access.add_user(name, PASSWORD, name.title())
        return app.login(name)

    return add


def success(response: Any) -> Any:
    assert response.is_success, response.text
    return response.json() if response.content else None


def come_back(client: TestClient, started: Json, **answer: str) -> Any:
    """What ORCID does after the user has agreed. The cookie of the session does not arrive."""
    query = {name: values[0] for name, values in parse_qs(urlsplit(started["address"]).query).items()}
    assert query["redirect_uri"] == f"{ADDRESS}/orcid/callback"
    cookies = {name: value for name, value in client.cookies.items() if name.startswith("bibliograph_orcid_")}
    header = "; ".join(f"{name}={value}" for name, value in cookies.items())
    parameters = {"state": query["state"], **answer}
    return TestClient(client.app).get("/orcid/callback", params=parameters, headers={"Cookie": header})


def connect(client: TestClient, **answer: str) -> Json:
    started = success(client.post(VISITS))
    come_back(client, started, **(answer or {"code": "right"}))
    progress: Json = success(client.get(f"{VISITS}/{started['id']}"))
    return progress


def test_connect_and_disconnect(orcid: Orcid, add_user: Callable[[str], TestClient]) -> None:
    ann = add_user("ann")
    assert success(ann.get(ACCOUNT)) == {"can_connect": True, "connected": None}
    started = success(ann.post(VISITS))
    address = urlsplit(started["address"])
    query = parse_qs(address.query)
    assert f"{address.scheme}://{address.netloc}{address.path}" == "https://orcid.org/oauth/authorize"
    assert (query["client_id"], query["scope"], query["response_type"]) == (["APP-1"], ["/authenticate"], ["code"])
    assert success(ann.get(f"{VISITS}/{started['id']}"))["state"] == "waiting"

    page = come_back(ann, started, code="right")
    assert page.status_code == 200 and "window.close()" in page.text
    assert success(ann.get(f"{VISITS}/{started['id']}"))["state"] == "done"
    assert orcid.forms[-1]["redirect_uri"] == f"{ADDRESS}/orcid/callback"
    connected = success(ann.get(ACCOUNT))["connected"]
    assert (connected["address"], connected["name"]) == ("https://orcid.org/0000-0002-1825-0097", "Josiah Carberry")
    # Each answer counts once
    assert come_back(ann, started, code="right").status_code == 400

    success(ann.delete(ACCOUNT))
    assert success(ann.get(ACCOUNT))["connected"] is None


def test_nobody_logs_in_with_orcid(app: RunningApp, admin: TestClient) -> None:
    # So administrators can connect an iD too, who cannot log in with accounts at other sites
    assert connect(admin)["state"] == "done"
    assert success(admin.get(ACCOUNT))["connected"]
    visitor = TestClient(app.app)
    assert success(visitor.get("/api/v1/session"))["login_ways"] == []
    assert visitor.post("/api/v1/session/external/orcid", json={"back": ""}).status_code == 404
    assert visitor.post(VISITS).status_code == visitor.get(ACCOUNT).status_code == 401


def test_an_id_belongs_to_one_user(add_user: Callable[[str], TestClient]) -> None:
    ann, ben = add_user("ann"), add_user("ben")
    assert connect(ann)["state"] == "done"
    refused = connect(ben)
    assert refused["state"] == "failed" and "Another user" in refused["message"]
    assert success(ben.get(ACCOUNT))["connected"] is None


def test_answers_that_do_not_count(
    orcid: Orcid, admin: TestClient, add_user: Callable[[str], TestClient], app: RunningApp
) -> None:
    ann, ben = add_user("ann"), add_user("ben")
    # Somebody sends Ann an address that would connect the iD of somebody else
    assert come_back(ann, success(ben.post(VISITS)), code="right").status_code == 400
    assert "not agreed" in connect(ann, error="access_denied")["message"]
    assert connect(ann, code="wrong")["state"] == "failed"
    for wrong in ({}, {"orcid": "0000-0002-1825-0098"}):
        orcid.who = wrong
        assert connect(ann)["state"] == "failed"
    assert success(ann.get(ACCOUNT))["connected"] is None
    headers = {"Origin": "https://example.org"}
    assert ann.post(VISITS, headers=headers).status_code == 400

    started = success(ann.post(VISITS))
    assert ben.get(f"{VISITS}/{started['id']}").status_code == 404
    success(ann.delete(f"{VISITS}/{started['id']}"))
    assert come_back(ann, started, code="right").status_code == 400


def test_names_are_optional_and_the_sandbox_is_separate(
    orcid: Orcid, admin: TestClient, add_user: Callable[[str], TestClient]
) -> None:
    success(admin.put(SETTINGS, json={**REGISTRATION, "site": "sandbox"}))
    orcid.who = {**JOSIAH, "name": None}
    ann = add_user("ann")
    assert connect(ann)["state"] == "done"
    connected = success(ann.get(ACCOUNT))["connected"]
    assert (connected["address"], connected["name"]) == ("https://sandbox.orcid.org/0000-0002-1825-0097", "")
    assert set(orcid.sites) == {"sandbox.orcid.org"}


def test_registration(app: RunningApp, orcid: Orcid) -> None:
    admin = app.login("admin")
    assert success(admin.get(ACCOUNT)) == {"can_connect": False, "connected": None}
    assert admin.post(VISITS).status_code == 400
    assert admin.post(f"{SETTINGS}/check").status_code == 400
    for wrong in ({"address": "http://example.org"}, {"address": "x"}, {"client_id": "a b"}):
        assert admin.put(SETTINGS, json={**REGISTRATION, **wrong}).status_code == 400, wrong
    success(admin.put(SETTINGS, json=REGISTRATION))
    user = app.core.access.find_user("admin")
    app.core.secrets.set("orcid.client_secret", user, "wrong")
    assert not admin.post(f"{SETTINGS}/check").is_success
    app.core.secrets.set("orcid.client_secret", user, "secret")
    assert f"{ADDRESS}/orcid/callback" in admin.post(f"{SETTINGS}/check").text
    assert success(admin.get(ACCOUNT))["can_connect"]

    # Without the registration, the connection stays, and can still be removed
    assert connect(admin)["state"] == "done"
    success(admin.put(SETTINGS, json={"address": None, "client_id": None, "site": None}))
    account = success(admin.get(ACCOUNT))
    assert account["connected"] and not account["can_connect"]
    success(admin.delete(ACCOUNT))


def test_guests_and_deleted_users(
    start_app: StartApp, app: RunningApp, admin: TestClient, add_user: Callable[[str], TestClient]
) -> None:
    ann = add_user("ann")
    connect(ann)
    app.core.access.delete_user(app.core.access.find_user("ann").id)
    assert connect(add_user("ben"))["state"] == "done"
    success(admin.put("/api/v1/plugins/guest_login", json={"enabled": True}))
    guest = TestClient(app.app)
    success(guest.post("/api/v1/session/guest"))
    assert not success(guest.get(ACCOUNT))["can_connect"]
    assert guest.post(VISITS).status_code == 403


def test_authors_who_are_users(app: RunningApp, orcid: Orcid, admin: TestClient) -> None:
    """The knowledge graph links the iD of an author with the user."""
    for plugin in ("graph", "relations", "authorities"):
        assert admin.put(f"/api/v1/plugins/{plugin}", json={"enabled": True}).status_code == 204
    settings = SETTINGS.replace("/orcid", "/graph")
    assert admin.put(settings, json={"base": "https://library.example.org/"}).status_code < 300
    mia = app.add_user("mia", "books", Right.MANAGE)
    author = {
        "role": "author",
        "family": "Carberry",
        "given": "Josiah",
        "pids": [f"https://orcid.org/{JOSIAH['orcid']}"],
    }
    item = {"key": "A", "type": "book", "version": 0, "fields": {"title": "Psychoceramics"}, "creators": [author]}
    [saved] = success(mia.post("/api/v1/plugins/references/libraries/books/items", json=[item]))
    assert saved["status"] == "saved", saved

    def found(private: bool = True) -> list[str]:
        text = "SELECT ?title { ?a dcterms:title ?title ; dcterms:creator ?b ; bg:createdBy ?c . ?b foaf:account ?c }"
        body = {"text": text, "libraries": ["books"], "private": private}
        return [row[0]["text"] for row in success(mia.post("/api/v1/plugins/graph/queries", json=body))["rows"]]

    assert found() == []
    assert connect(mia, code="right")["state"] == "done"
    assert found() == ["Psychoceramics"]
    assert found(private=False) == []
    assert mia.delete(ACCOUNT).status_code == 204
    assert found() == []
