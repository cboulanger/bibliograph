from pathlib import Path

import pytest
from bibliograph.access import Access, ExternalUser, LoginLimit, LoginProvider, LoginRules, Right, User
from bibliograph.database import Database
from bibliograph.errors import Conflict, Forbidden, InvalidRequest, LoginFailed, NotFound, TooManyAttempts
from bibliograph.schema import APP_MIGRATIONS
from bibliograph.testing import PASSWORD

from conftest import StartApp


class Directory(LoginProvider):
    """Knows one user, whose groups can change."""

    def __init__(self) -> None:
        self.groups = ["Library", "Staff"]

    def authenticate(self, username: str, password: str) -> ExternalUser | None:
        return ExternalUser("eve", "Eve", groups=self.groups) if (username, password) == ("eve", "secret") else None


@pytest.fixture
def providers() -> list[tuple[str, LoginProvider]]:
    return []


@pytest.fixture
def access(tmp_path: Path, providers: list[tuple[str, LoginProvider]]) -> Access:
    database = Database(tmp_path / "app.db", lambda: APP_MIGRATIONS)
    with database.write() as connection:
        connection.executemany("INSERT INTO libraries (id, name) VALUES (?, ?)", [("a", "A"), ("b", "B")])
    return Access(database, lambda: providers, lambda: LoginRules(3600, attempts=10, window=300))


def test_projects_give_rights(access: Access) -> None:
    ann = access.add_user("ann", "password")
    first, second = access.add_project("First"), access.add_project("Second")
    access.set_library(first.id, "a", read_only=True)
    access.set_library(first.id, "b")
    assert access.libraries(ann) == []

    access.set_member(first.id, ann.id, Right.EDIT)
    assert [(library.id, library.right) for library in access.libraries(ann)] == [("a", Right.VIEW), ("b", Right.EDIT)]

    # The highest right of all projects counts
    access.set_library(second.id, "a")
    access.set_member(second.id, ann.id, Right.MANAGE)
    assert access.require(ann, "a", Right.MANAGE).right is Right.MANAGE

    access.set_member(second.id, ann.id, None)
    with pytest.raises(Forbidden):
        access.require(ann, "a", Right.EDIT)
    access.delete_project(first.id)
    with pytest.raises(NotFound):
        access.require(ann, "a", Right.VIEW)


def test_projects_of_a_user(access: Access) -> None:
    ann = access.add_user("ann", "password")
    second, first, empty = access.add_project("second"), access.add_project("First"), access.add_project("Zero")
    access.set_library(access.add_project("Of somebody else").id, "a")
    for project in (first, second, empty):
        access.set_member(project.id, ann.id, Right.VIEW)
    access.set_library(first.id, "b")
    access.set_library(first.id, "a")
    access.set_library(second.id, "a")
    found = [(project.name, list(project.libraries)) for project in access.projects_of(ann)]
    assert found == [("First", ["a", "b"]), ("second", ["a"]), ("Zero", [])]


def test_administrators_need_a_project_too(access: Access) -> None:
    admin = access.add_user("admin", "password", is_admin=True)
    access.set_library(access.add_project("First").id, "a")
    assert access.libraries(admin) == []


def test_libraries_for_administrators(access: Access) -> None:
    admin, ann = access.add_user("admin", "password", is_admin=True), access.add_user("ann", "password")
    project = access.add_project("First")
    access.set_library(project.id, "a")
    for user in (admin, ann):
        access.set_member(project.id, user.id, Right.VIEW)
    with access._database.write() as connection:
        connection.execute("UPDATE libraries SET admin_only = 1 WHERE id = 'b'")
    assert [(library.id, library.right) for library in access.libraries(admin)] == [
        ("a", Right.VIEW),
        ("b", Right.MANAGE),
    ]
    assert [list(project.libraries) for project in access.projects_of(admin)] == [[], ["a"], ["b"]]
    assert [library.id for library in access.libraries(ann)] == ["a"]
    assert len(access.projects_of(ann)) == 1
    with pytest.raises(InvalidRequest):
        access.set_library(project.id, "b")


def rights(access: Access, user: User) -> dict[str, Right]:
    return {library.id: library.right for library in access.libraries(user)}


def test_owners_share_their_libraries(access: Access) -> None:
    ann, ben = access.add_user("ann", "password"), access.add_user("ben", "password")
    access.set_owner("a", ann.id)
    assert rights(access, ann) == {"a": Right.MANAGE}
    assert access.owner("a") == ann
    assert access.owner("b") is None

    access.share("a", ben.id, Right.VIEW)
    assert rights(access, ben) == {"a": Right.VIEW}
    [library] = access.libraries(ben)
    assert (library.owner, library.is_shared) == (ann, True)
    # The highest right counts, wherever it comes from
    project = access.add_project("Project")
    access.set_library(project.id, "a")
    access.set_member(project.id, ben.id, Right.EDIT)
    assert rights(access, ben) == {"a": Right.EDIT}
    assert access.projects_with("a") == [project]
    access.share("a", ben.id, Right.MANAGE)
    assert rights(access, ben) == {"a": Right.MANAGE}
    assert [(group.id, list(group.libraries)) for group in access.projects_of(ben)] == [
        ("shared", ["a"]),
        (project.id, ["a"]),
    ]
    assert [(group.id, list(group.libraries)) for group in access.projects_of(ann)] == [("own", ["a"])]

    with pytest.raises(InvalidRequest):
        access.share("a", ann.id, Right.VIEW)
    with pytest.raises(NotFound):
        access.share("a", "unknown", Right.VIEW)
    with pytest.raises(NotFound):
        access.share("unknown", ben.id, Right.VIEW)
    access.delete_project(project.id)
    access.share("a", ben.id, None)
    assert access.libraries(ben) == []


def test_handing_over_a_library(access: Access) -> None:
    ann, ben = access.add_user("ann", "password"), access.add_user("ben", "password")
    access.set_owner("a", ann.id)
    access.share("a", ben.id, Right.VIEW)
    access.set_owner("a", ben.id)
    assert access.owner("a") == ben
    assert [(member.user, member.role) for member in access.people("a")] == [(ann, Right.MANAGE)]
    with pytest.raises(NotFound):
        access.set_owner("a", "unknown")
    access.set_owner("a", None)
    assert access.owner("a") is None
    # The library outlives its owner
    access.set_owner("a", ann.id)
    access.delete_user(ann.id)
    assert access.owner("a") is None
    assert rights(access, ben) == {"a": Right.MANAGE}


def test_who_may_create_libraries(access: Access) -> None:
    ann, admin = access.add_user("ann", "password"), access.add_user("admin", "password", is_admin=True)
    assert (access.may_create(ann), access.may_create(admin)) == (False, True)
    with pytest.raises(Forbidden):
        access.require_creator(ann)
    assert access.projects_of(ann) == []
    access.update_user(ann.id, "Ann", "", is_admin=False, may_create=True)
    access.update_user(ann.id, "Ann", "", is_admin=False)
    access.require_creator(ann)
    # So that the client can show where to create the first one
    assert [group.id for group in access.projects_of(ann)] == ["own"]


def test_libraries_for_administrators_are_not_shared(access: Access) -> None:
    ann = access.add_user("ann", "password")
    with access._database.write() as connection:
        connection.execute("UPDATE libraries SET admin_only = 1 WHERE id = 'b'")
    with pytest.raises(InvalidRequest):
        access.share("b", ann.id, Right.VIEW)
    with pytest.raises(InvalidRequest):
        access.set_owner("b", ann.id)


def test_names_of_libraries_may_repeat_after_an_update(tmp_path: Path) -> None:
    file = tmp_path / "old.db"
    with Database(file, lambda: APP_MIGRATIONS[:4]).write() as connection:
        connection.execute("INSERT INTO libraries (id, name, kind) VALUES ('a', 'A', 'remote')")
        connection.execute("INSERT INTO projects VALUES ('p', 'P')")
        connection.execute("INSERT INTO project_libraries VALUES ('p', 'a', 1)")
        connection.execute("INSERT INTO library_settings VALUES ('a', 'plugin', 'name', 'value')")
    with Database(file, lambda: APP_MIGRATIONS).write() as connection:
        connection.execute("INSERT INTO libraries (id, name) VALUES ('b', 'A')")
        assert [tuple(row) for row in connection.execute("SELECT id, kind, owner FROM libraries ORDER BY id")] == [
            ("a", "remote", None),
            ("b", "local", None),
        ]
        for table in ("project_libraries", "library_settings"):
            assert connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 1
        connection.execute("DELETE FROM libraries WHERE id = 'a'")
        assert connection.execute("SELECT COUNT(*) FROM library_settings").fetchone()[0] == 0


def test_groups_give_no_rights(access: Access) -> None:
    ann = access.add_user("ann", "password")
    access.add_group("Staff", [ann.id])
    assert [group.name for group in access.groups(ann)] == ["Staff"]
    assert access.libraries(ann) == []


def test_invalid_values(access: Access) -> None:
    access.add_user("ann", "password")
    with pytest.raises(Conflict):
        access.add_user("Ann", "password")
    with pytest.raises(InvalidRequest):
        access.add_user(" ", "password")
    with pytest.raises(InvalidRequest):
        access.add_user("bob", "short")
    with pytest.raises(NotFound):
        access.set_library("unknown", "a")


def test_sessions_end(access: Access) -> None:
    ann = access.add_user("ann", "password")
    _, token = access.login("ann", "password", "")
    assert access.session_user(token) == ann
    assert access.session_user("other") is None
    access.set_password(ann.id, "new password")
    assert access.session_user(token) is None
    _, token = access.login("ANN", "new password", "")
    access.deactivate_user(ann.id)
    assert access.session_user(token) is None
    with pytest.raises(LoginFailed):
        access.login("ann", "new password", "")


def test_too_many_failed_logins(access: Access) -> None:
    access.add_user("ann", "password")
    for _ in range(10):
        with pytest.raises(LoginFailed):
            access.login("ann", "wrong", "1.2.3.4")
    with pytest.raises(TooManyAttempts):
        access.login("ann", "password", "1.2.3.4")
    access.login("ann", "password", "5.6.7.8")


def test_login_limit_forgets() -> None:
    limit = LoginLimit(lambda: LoginRules(3600, attempts=1, window=0))
    limit.failed("key")
    limit.check("key")


def test_login_provider(access: Access, providers: list[tuple[str, LoginProvider]]) -> None:
    directory = Directory()
    with pytest.raises(LoginFailed):
        access.login("eve", "secret", "")
    providers.append(("ldap", directory))
    eve, _ = access.login("eve", "secret", "")
    assert [group.name for group in access.groups(eve)] == ["Library", "Staff"]

    directory.groups = ["Staff"]
    assert access.login("eve", "secret", "")[0].id == eve.id
    assert [group.name for group in access.groups(eve)] == ["Staff"]
    with pytest.raises(LoginFailed):
        access.login("eve", "", "")


def test_login_provider_cannot_take_over_users(access: Access, providers: list[tuple[str, LoginProvider]]) -> None:
    access.add_user("eve", "password", is_admin=True)
    providers.append(("ldap", Directory()))
    with pytest.raises(LoginFailed):
        access.login("eve", "secret", "")


def test_delete_a_user(start_app: StartApp) -> None:
    app = start_app()
    access = app.core.access
    ann = app.add_user("ann", "books", Right.MANAGE)
    user = access.find_user("ann")
    app.add_user("bob", "books", Right.VIEW)
    access.delete_user(user.id)
    assert ann.get("/api/v1/session").json()["user"] is None
    assert [member.user.username for member in access.members(access.find_project("books").id)] == ["bob"]
    with pytest.raises(NotFound):
        access.delete_user(user.id)
    # Somebody else with the same name is another user
    assert access.add_user("ann", PASSWORD).id != user.id
