import time

from bibliograph.testing import PASSWORD
from fastapi.testclient import TestClient

from conftest import StartApp

SETTINGS = "/api/v1/plugins/access_admin/plugin-settings/core"
COOKIE = "bibliograph_session"


def change(admin: TestClient, **values: object) -> None:
    response = admin.put(SETTINGS, json=values)
    assert response.status_code == 204, response.text


def test_limits(start_app: StartApp) -> None:
    app = start_app()
    admin = app.login("admin")
    for values in ({"session_days": 0}, {"session_days": 366}, {"login_attempts": 2}, {"login_minutes": 1441}):
        assert admin.put(SETTINGS, json=values).status_code == 400
    message = admin.put(SETTINGS, json={"session_days": 366}).json()["message"]
    assert "from 1 to 365" in message
    assert app.core.own_settings.stored() == []


def test_only_administrators_change_them(start_app: StartApp) -> None:
    app = start_app()
    assert app.client.put(SETTINGS, json={"session_days": 1}).status_code == 401
    assert app.add_user("ann").put(SETTINGS, json={"session_days": 1}).status_code == 403


def test_everybody_reads_the_login_message(start_app: StartApp) -> None:
    app = start_app()
    change(app.login("admin"), login_message=" Closed on Monday ")
    assert app.client.get("/api/v1/session").json()["login_message"] == "Closed on Monday"


def test_shorter_sessions_end_at_once(start_app: StartApp) -> None:
    app = start_app()
    admin, ann = app.login("admin"), app.add_user("ann")
    with app.core.database.write() as connection:
        connection.execute(
            "UPDATE sessions SET last_used = ? WHERE user_id = (SELECT id FROM users WHERE username = 'ann')",
            (time.time() - 2 * 24 * 3600,),
        )
    token = ann.cookies[COOKIE]
    assert app.core.access.session_user(token) is not None
    change(admin, session_days=1)
    assert ann.get("/api/v1/session").json()["user"] is None


def test_login_attempts_apply_at_once(start_app: StartApp) -> None:
    app = start_app()
    change(app.login("admin"), login_attempts=3)
    app.add_user("ann")
    for _ in range(3):
        assert app.client.post("/api/v1/session", json={"username": "ann", "password": "wrong"}).status_code == 401
    assert app.client.post("/api/v1/session", json={"username": "ann", "password": PASSWORD}).status_code == 429


def test_use_renews_the_cookie(start_app: StartApp) -> None:
    app = start_app()
    ann = app.add_user("ann")
    assert "set-cookie" not in ann.get("/api/v1/session").headers
    with app.core.database.write() as connection:
        connection.execute("UPDATE sessions SET last_used = last_used - 7200")
    token = ann.cookies[COOKIE]
    assert app.core.access.session_user(token) is not None  # does not extend the session
    cookie = ann.get("/api/v1/active-plugins").headers["set-cookie"]
    assert f"{COOKIE}={token}" in cookie and f"Max-Age={14 * 24 * 3600}" in cookie and "HttpOnly" in cookie
    assert "set-cookie" not in ann.get("/api/v1/session").headers
