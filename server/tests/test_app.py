from pathlib import Path

from bibliograph.app import create_app
from bibliograph.config import Settings
from bibliograph.testing import PASSWORD, RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp


def test_health(start_app: StartApp) -> None:
    response = start_app().client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_serves_the_client(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("client")
    client = TestClient(create_app(Settings(data_dir=tmp_path / "data", client_dir=tmp_path)))
    assert client.get("/").text == "client"
    assert client.get("/api/v1/unknown").json()["code"] == "not_found"


def test_browsers_ask_for_changes_of_the_client(tmp_path: Path) -> None:
    script = tmp_path / "index.js"
    script.write_text("old")
    client = TestClient(create_app(Settings(data_dir=tmp_path / "data", client_dir=tmp_path)))
    response = client.get("/index.js")
    assert response.headers["cache-control"] == "no-cache"

    known = {"if-none-match": response.headers["etag"]}
    unchanged = client.get("/index.js", headers=known)
    assert (unchanged.status_code, unchanged.headers["cache-control"]) == (304, "no-cache")

    script.write_text("new client")
    assert client.get("/index.js", headers=known).text == "new client"


def test_starts_without_a_compiled_client(start_app: StartApp) -> None:
    assert start_app().client.get("/").status_code == 404


def test_login_and_logout(start_app: StartApp) -> None:
    client = start_app().client
    assert client.get("/api/v1/session").json() == {
        "user": None,
        "login_message": "",
        "guest_notice": None,
        "login_ways": [],
        "arrival": None,
        "libraries": [],
        "projects": [],
        "public": None,
    }

    assert client.post("/api/v1/session", json={"username": "admin", "password": "wrong"}).status_code == 401
    response = client.post("/api/v1/session", json={"username": "admin", "password": PASSWORD})
    assert response.json()["user"]["username"] == "admin"
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    token = client.cookies["bibliograph_session"]
    assert client.get("/api/v1/session").json()["user"]["is_admin"]

    assert client.delete("/api/v1/session").status_code == 204
    client.cookies.set("bibliograph_session", token)
    assert client.get("/api/v1/session").json()["user"] is None


def test_refuses_changes_from_other_sites(start_app: StartApp) -> None:
    app = start_app()
    body = {"username": "admin", "password": PASSWORD}
    for origin, status in (("cross-site", 403), ("same-site", 403), ("same-origin", 200)):
        response = app.client.post("/api/v1/session", json=body, headers={"sec-fetch-site": origin})
        assert response.status_code == status


def test_only_administrators_manage_plugins(start_app: StartApp) -> None:
    app = start_app()
    assert app.client.get("/api/v1/plugins").status_code == 401
    assert app.add_user("ann").get("/api/v1/plugins").status_code == 403
    assert app.login("admin").get("/api/v1/plugins").status_code == 200


def test_every_route_has_a_permission(start_app: StartApp) -> None:
    """Without login, only these routes answer."""
    app: RunningApp = start_app()
    public = set()
    for path, operations in app.app.openapi()["paths"].items():
        for method in operations:
            url = path.replace("{", "").replace("}", "")
            if app.client.request(method, url, json={}).status_code != 401:
                public.add(f"{method} {path}")
    # The permanent address of an item, from the plugin `graph`, only leads to other addresses, which check the rights
    public.discard("get /id/{library_id}/{key}")
    # The pages of the add-in for Word, from the plugin `word_citations`, are fixed files without any data
    public.discard("get /word/{name}")
    # Zotero and ORCID send users here, without the cookie of their session. Another cookie says who has started the request
    public -= {"get /zotero/callback", "get /orcid/callback"}
    session = {f"{method} /api/v1/session" for method in ("get", "post", "delete")}
    # It refuses everybody as long as no plugin lets guests in
    session.add("post /api/v1/session/guest")
    # These concern only who has no session yet, like the login itself
    session |= {
        "post /api/v1/session/external/{provider}",
        "delete /api/v1/session/external",
        "post /api/v1/session/account",
    }
    assert public == {"get /api/v1/health", *session}
