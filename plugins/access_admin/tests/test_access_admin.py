from typing import Any

from bibliograph.access import Right
from bibliograph.library_settings import LibrarySettings, LibrarySettingsStore
from bibliograph.plugin_settings import SettingField
from bibliograph.testing import PASSWORD
from fastapi.testclient import TestClient

from conftest import StartApp

URL = "/api/v1/plugins/access_admin"


def overview(client: TestClient) -> dict[str, Any]:
    result: dict[str, Any] = client.get(f"{URL}/overview").json()
    return result


def create(client: TestClient, what: str, **values: str) -> str:
    response = client.post(f"{URL}/{what}", json=values)
    assert response.status_code == 200, response.text
    new_id: str = response.json()["id"]
    return new_id


def put(client: TestClient, path: str, **values: str | bool | None) -> int:
    return client.put(f"{URL}/{path}", json=values).status_code


def libraries(client: TestClient) -> dict[str, str]:
    return {library["id"]: library["right"] for library in client.get("/api/v1/session").json()["libraries"]}


def test_from_nothing_to_a_shared_library(start_app: StartApp) -> None:
    running_app = start_app("access_admin")
    admin = running_app.login("admin")
    ann_id = create(admin, "users", username="ann", password=PASSWORD, name="Ann")
    ann = running_app.login("ann")
    assert overview(ann) == {
        "is_admin": False,
        "users": [],
        "groups": [],
        "projects": [],
        "libraries": [],
        "kinds": [],
    }
    project = create(admin, "projects", name="Project")
    create(admin, "libraries", id="books", name="Books")
    assert admin.post(f"{URL}/libraries", json={"id": "x", "kind": "nonsense"}).status_code == 400
    assert put(admin, f"projects/{project}/libraries", library="books") == 204
    assert put(admin, f"projects/{project}/members", username="ANN", role="editor") == 204
    assert libraries(ann) == {"books": "edit"}

    assert put(admin, f"projects/{project}/libraries", library="books", read_only=True) == 204
    assert libraries(ann) == {"books": "view"}
    assert put(admin, "libraries/books", name="Old books") == 204
    assert put(admin, f"projects/{project}", name="Old project") == 204
    [info] = overview(admin)["projects"]
    assert info == {
        "id": project,
        "name": "Old project",
        "members": [{"username": "ann", "name": "Ann", "role": "editor"}],
        "libraries": [{"id": "books", "name": "Old books", "read_only": True}],
    }

    assert put(admin, f"users/{ann_id}", name="Ann B", email="a@example.org", is_admin=False, is_active=False) == 204
    assert ann.get("/api/v1/session").json()["user"] is None
    assert put(admin, f"users/{ann_id}", name="Ann B", is_admin=False, is_active=True) == 204
    assert libraries(running_app.login("ann")) == {"books": "view"}

    assert admin.delete(f"{URL}/libraries/books").status_code == 204
    assert admin.delete(f"{URL}/projects/{project}").status_code == 204
    assert overview(admin)["projects"] == overview(admin)["libraries"] == []


def test_only_administrators(start_app: StartApp) -> None:
    running_app = start_app("access_admin")
    ann = running_app.add_user("ann", "books", Right.EDIT)
    project = running_app.core.access.find_project("books").id
    for what in ("users", "groups", "projects", "libraries"):
        values = {"username": "x", "password": PASSWORD, "name": "x", "id": "x"}
        assert ann.post(f"{URL}/{what}", json=values).status_code == 403
        if what != "users":  # They cannot be deleted
            # Owners delete their libraries, but this is none that she could see
            assert ann.delete(f"{URL}/{what}/x").status_code == (404 if what == "libraries" else 403)
    assert put(ann, "users/x/password", password=PASSWORD) == 403
    assert put(ann, f"projects/{project}/members", username="ann", role="manager") == 403
    assert put(ann, f"projects/{project}", name="x") == 403


def test_managers_change_their_project_only(start_app: StartApp) -> None:
    running_app = start_app("access_admin")
    ann = running_app.add_user("ann", "books", Right.MANAGE)
    bob = running_app.add_user("bob", "other", Right.MANAGE)
    access = running_app.core.access
    [books, other] = [access.find_project(name).id for name in ("books", "other")]
    info = overview(ann)
    assert [project["name"] for project in info["projects"]] == ["books"]
    assert [library["id"] for library in info["libraries"]] == ["books"]
    assert info["users"] == []

    assert put(ann, f"projects/{books}/members", username="bob", role="viewer") == 204
    assert libraries(bob) == {"books": "view", "other": "manage"}
    assert put(ann, f"projects/{books}/members", username="bob", role="king") == 400
    assert put(ann, f"projects/{books}/members", username="nobody", role="viewer") == 404
    assert put(ann, f"projects/{other}/members", username="ann", role="viewer") == 403

    # Neither a foreign library nor the limit of one can be changed
    assert put(ann, f"projects/{books}/libraries", library="other") == 404
    access.set_library(books, "other", read_only=True)
    assert put(ann, f"projects/{books}/libraries", library="other", read_only=False) == 403
    assert put(bob, f"projects/{other}/libraries", library="books") == 403
    assert put(ann, f"projects/{books}/libraries", library="other", is_member=False) == 204
    assert put(ann, f"projects/{books}/members", username="bob", role=None) == 204
    assert libraries(bob) == {"other": "manage"}


def test_an_administrator_remains(start_app: StartApp) -> None:
    running_app = start_app("access_admin")
    admin = running_app.login("admin")
    [own] = overview(admin)["users"]
    assert put(admin, f"users/{own['id']}", name="Admin", is_admin=False, is_active=True) == 400
    assert put(admin, f"users/{own['id']}", name="Admin", is_admin=True, is_active=False) == 400
    assert put(admin, f"users/{own['id']}", name="The admin", is_admin=True, is_active=True) == 204
    assert put(admin, "users/unknown", name="x", is_admin=True, is_active=True) == 404


def test_groups(start_app: StartApp) -> None:
    running_app = start_app("access_admin")
    admin = running_app.login("admin")
    running_app.add_user("ann")
    group = create(admin, "groups", name="Staff")
    assert put(admin, f"groups/{group}/members", username="ann", is_member=True) == 204
    assert put(admin, f"groups/{group}/members", username="ann", is_member=True) == 204
    assert put(admin, f"groups/{group}", name="All staff") == 204
    [info] = overview(admin)["groups"]
    assert (info["name"], [member["username"] for member in info["members"]]) == ("All staff", ["ann"])
    assert put(admin, f"groups/{group}/members", username="ann", is_member=False) == 204
    assert overview(admin)["groups"][0]["members"] == []
    assert admin.delete(f"{URL}/groups/{group}").status_code == 204
    assert admin.delete(f"{URL}/groups/{group}").status_code == 404


def test_own_password(start_app: StartApp) -> None:
    running_app = start_app("access_admin")
    ann = running_app.add_user("ann")
    assert put(ann, "own-password", old="wrong", new="new password") == 400
    assert put(ann, "own-password", old=PASSWORD, new="short") == 400
    assert put(ann, "own-password", old=PASSWORD, new="new password") == 204
    assert ann.get("/api/v1/session").json()["user"] is None
    credentials = {"username": "ann", "password": "new password"}
    assert ann.post("/api/v1/session", json=credentials).status_code == 200
    # Guessing is limited as for the login
    for _ in range(10):
        put(ann, "own-password", old="wrong", new="new password")
    assert put(ann, "own-password", old="new password", new="newer password") == 429


def test_owners_share_their_libraries(start_app: StartApp) -> None:
    running_app = start_app("access_admin")
    admin = running_app.login("admin")
    for name in ("ann", "ben", "eve"):
        create(admin, "users", username=name, password=PASSWORD, name=name.title())
    ann, ben, eve = (running_app.login(name) for name in ("ann", "ben", "eve"))
    create(admin, "libraries", id="books", name="Books")
    create(admin, "libraries", id="others", name="Books")
    assert put(admin, "libraries/books/people", username="ann", role="owner") == 204
    assert libraries(ann) == {"books": "manage"}
    # Administrators decide about the library, but cannot open it
    assert libraries(admin) == {}

    assert put(ann, "libraries/books/people", username="BEN", role="viewer") == 204
    [seen] = ben.get("/api/v1/session").json()["libraries"]
    assert seen == {
        "id": "books",
        "name": "Books",
        "right": "view",
        "owner": {"username": "ann", "name": "Ann"},
        "is_shared": True,
    }
    assert put(ann, "libraries/books/people", username="nobody", role="viewer") == 404
    assert put(ann, "libraries/books/people", username="eve", role="nonsense") == 400
    assert put(ann, "libraries/others/people", username="eve", role="viewer") == 404
    for path in ("libraries/books", "libraries/books/people"):
        assert put(ben, path, name="X", username="eve", role="viewer") == 403
        assert put(eve, path, name="X", username="eve", role="viewer") == 404
    assert ben.get(f"{URL}/libraries/books/sharing").status_code == 403

    # Managers share it too, but only the owner deletes it or hands it over
    assert put(ann, "libraries/books/people", username="ben", role="manager") == 204
    assert put(ben, "libraries/books/people", username="eve", role="editor") == 204
    assert put(ben, "libraries/books", name="Old books") == 204
    assert put(ben, "libraries/books/people", username="ben", role="owner") == 403
    assert ben.delete(f"{URL}/libraries/books").status_code == 403
    project = create(admin, "projects", name="Secret")
    assert put(admin, f"projects/{project}/libraries", library="books") == 204
    sharing = ben.get(f"{URL}/libraries/books/sharing").json()
    assert sharing == {
        "owner": {"username": "ann", "name": "Ann"},
        "people": [
            {"username": "ben", "name": "Ben", "role": "manager"},
            {"username": "eve", "name": "Eve", "role": "editor"},
        ],
        "projects": [],
        "other_projects": 1,
        "can_hand_over": False,
        "notice": {},
    }
    assert admin.get(f"{URL}/libraries/books/sharing").json()["projects"] == ["Secret"]
    [info] = [each for each in overview(admin)["libraries"] if each["id"] == "books"]
    assert (info["owner"]["username"], info["people"], info["projects"]) == ("ann", 2, 1)

    assert put(ann, "libraries/books/people", username="ben", role="owner") == 204
    assert ann.get(f"{URL}/libraries/books/sharing").json()["can_hand_over"] is False
    assert ann.delete(f"{URL}/libraries/books").status_code == 403
    assert put(ben, "libraries/books/people", username="ann", role=None) == 204
    assert libraries(ann) == {}
    assert ben.delete(f"{URL}/libraries/books").status_code == 204
    assert libraries(eve) == {}


def test_users_create_libraries_if_they_may(start_app: StartApp) -> None:
    running_app = start_app("access_admin")
    admin = running_app.login("admin")
    ann_id = create(admin, "users", username="ann", password=PASSWORD)
    ann = running_app.login("ann")
    assert ann.post(f"{URL}/own-libraries", json={"name": "Maps"}).status_code == 403
    assert ann.get("/api/v1/session").json()["user"]["may_create"] is False
    assert put(admin, f"users/{ann_id}", name="Ann", is_admin=False, is_active=True, may_create=True) == 204
    assert ann.get("/api/v1/session").json()["user"]["may_create"] is True
    assert create(ann, "own-libraries", name="Maps") == "maps"
    assert create(admin, "own-libraries", name="Maps") == "maps-2"
    assert libraries(ann) == {"maps": "manage"}

    # What is there stays
    assert put(admin, f"users/{ann_id}", name="Ann", is_admin=False, is_active=True, may_create=False) == 204
    assert libraries(ann) == {"maps": "manage"}
    assert ann.post(f"{URL}/own-libraries", json={"name": "Maps"}).status_code == 403

    # What administrators decide for new users
    assert put(admin, "plugin-settings/core", new_users_create=True) == 204
    create(admin, "users", username="ben", password=PASSWORD)
    assert create(running_app.login("ben"), "own-libraries", name="Notes") == "notes"


def test_who_changes_which_settings_of_a_library(start_app: StartApp) -> None:
    fields = [
        SettingField(id="open", labels={"en": "Open"}),
        SettingField(id="account", labels={"en": "Account"}, changed_by="owner"),
        SettingField(id="directory", labels={"en": "Directory"}, changed_by="administrators"),
    ]
    running_app = start_app("access_admin")
    core = running_app.core
    store = LibrarySettingsStore(core.database, core.secrets, "test")
    settings = LibrarySettings("test", store, fields, for_managers=True)
    core.services.add(LibrarySettings, "test", settings)
    admin = running_app.login("admin")
    for name in ("ann", "ben"):
        create(admin, "users", username=name, password=PASSWORD)
    ann, ben = running_app.login("ann"), running_app.login("ben")
    create(admin, "libraries", id="books", name="Books")

    def shown(client: TestClient) -> list[str]:
        found = [each for each in client.get(f"{URL}/library-settings").json() if each["plugin"] == "test"]
        return [field["id"] for each in found for field in each["fields"]]

    assert shown(admin) == ["open", "account", "directory"]
    assert put(admin, "library-settings/books/test", account="x", directory="y") == 204
    assert put(admin, "libraries/books/people", username="ann", role="owner") == 204
    assert put(admin, "libraries/books/people", username="ben", role="manager") == 204
    assert (shown(admin), shown(ann), shown(ben)) == (["open", "directory"], ["open", "account"], ["open"])
    assert put(admin, "library-settings/books/test", account="z") == 403
    assert put(ann, "library-settings/books/test", open="1", account="z") == 204
    assert put(ann, "library-settings/books/test", directory="/") == 403
    assert put(ben, "library-settings/books/test", open="2") == 204
    assert put(ben, "library-settings/books/test", open="3", account="w") == 403
    assert settings.of("books").values() == {"open": "2", "account": "z", "directory": "y"}
