"""Accounts for visitors."""

import pytest
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

GUEST = "/api/v1/session/guest"
DEMO = "/api/v1/plugins/demo"
REFERENCES = "/api/v1/plugins/references"


def enter(app: RunningApp, address: str = "192.0.2.1") -> TestClient:
    client = TestClient(app.app, client=(address, 50000))
    response = client.post(GUEST)
    assert response.status_code == 200, response.text
    return client


def change_setting(app: RunningApp, name: str, value: int) -> None:
    with app.core.database.write() as connection:
        connection.execute(
            "INSERT INTO settings VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            (f"guest_login.{name}", str(value)),
        )


def was_here(app: RunningApp, client: TestClient, days_ago: float) -> None:
    user = client.get("/api/v1/session").json()["user"]["id"]
    with app.core.database.write() as connection:
        connection.execute("UPDATE sessions SET last_used = last_used - ? WHERE user_id = ?", (days_ago * 86400, user))


def usernames(app: RunningApp) -> set[str]:
    return {account.user.username for account in app.core.access.accounts()}


@pytest.mark.parametrize("plugins", [(), ("demo",)])
def test_nobody_comes_in_without_the_plugin(start_app: StartApp, plugins: tuple[str, ...]) -> None:
    app = start_app(*plugins)
    assert app.client.get("/api/v1/session").json()["guest_notice"] is None
    assert app.client.post(GUEST).status_code == 403


def test_guest(start_app: StartApp) -> None:
    app = start_app("guest_login")
    app.add_user("ann", "secret")
    assert "7 days" in app.client.get("/api/v1/session").json()["guest_notice"]["en"]
    guest = enter(app)
    session = guest.get("/api/v1/session").json()
    assert session["user"]["username"].startswith("guest-")
    assert not session["user"]["is_admin"]
    assert session["libraries"] == session["projects"] == []
    assert guest.get(f"{REFERENCES}/libraries/secret").status_code == 404
    assert guest.get("/api/v1/plugins").status_code == 403
    credentials = {"username": session["user"]["username"], "password": ""}
    assert app.client.post("/api/v1/session", json=credentials).status_code == 401


def test_guests_of_a_demo_see_only_their_own_libraries(start_app: StartApp) -> None:
    app = start_app("guest_login", "demo")
    one, two = enter(app), enter(app)
    mine, others = one.post(f"{DEMO}/libraries").json(), two.post(f"{DEMO}/libraries").json()
    assert {each["id"] for each in one.get("/api/v1/session").json()["libraries"]} == {mine["library"], mine["second"]}
    assert one.get(f"{REFERENCES}/libraries/{others['library']}").status_code == 404
    # Otherwise the answer would tell whether there is such a user
    member = {"username": "admin", "role": "viewer"}
    change = one.put(f"/api/v1/plugins/access_admin/projects/{mine['project']}/members", json=member)
    assert change.status_code == 403


def test_old_guests_are_deleted_with_their_data(start_app: StartApp) -> None:
    app = start_app("guest_login", "demo")
    old, recent, gone = enter(app), enter(app), enter(app)
    ann = app.add_user("ann")
    kept = [each.post(f"{DEMO}/libraries").json() for each in (recent, ann)]
    old.post(f"{DEMO}/libraries")
    assert old.put("/api/v1/plugins/preferences/values", json={"values": {"a": 1}}).status_code == 204
    was_here(app, old, 8)
    was_here(app, recent, 6)
    was_here(app, ann, 8)
    gone.delete("/api/v1/session")

    enter(app)
    app.settle()
    assert old.get("/api/v1/session").json()["user"] is None
    assert recent.get("/api/v1/session").json()["user"]
    assert len(usernames(app)) == 4
    assert {each.id for each in app.core.libraries.list()} == {
        each[name] for each in kept for name in ("library", "second")
    }
    assert len(app.core.access.projects()) == 2
    with app.core.database.read() as connection:
        for table in ("preferences_values", "demo_libraries", "guest_login_uploads"):
            users = {row["user_id"] for row in connection.execute(f"SELECT user_id FROM {table}")}
            assert users <= {account.user.id for account in app.core.access.accounts()}, table


def test_number_of_guests(start_app: StartApp) -> None:
    app = start_app("guest_login")
    change_setting(app, "guests", 2)
    first = enter(app)
    enter(app)
    refused = app.client.post(GUEST)
    assert refused.status_code == 429
    assert "too many guests" in refused.json()["message"]
    first.delete("/api/v1/session")
    enter(app)


def test_new_guests_from_one_network(start_app: StartApp) -> None:
    app = start_app("guest_login")
    for number in range(5):
        enter(app, f"2001:db8::{number}")
    assert TestClient(app.app, client=("2001:db8::9", 1)).post(GUEST).status_code == 429
    enter(app, "2001:db8:0:1::1")


def test_uploads(start_app: StartApp) -> None:
    app = start_app("guest_login", "demo")
    change_setting(app, "megabytes", 1)
    guest, ann = enter(app), app.add_user("ann")
    for client, expected in ((guest, [200, 403, 200]), (ann, [200, 200, 200])):
        library = client.post(f"{DEMO}/libraries").json()["library"]
        address = f"{REFERENCES}/libraries/{library}/items/EHRL1913/files?name=a.txt"
        sizes = (600_000, 600_000, 1000)
        answers = [client.post(address, content=b"a" * size).status_code for size in sizes]
        assert answers == expected
    parts = guest.post(address, content=iter([b"a"]))
    assert parts.status_code == 403
