"""Users, groups, projects, and who may do what with a library."""

import base64
import hashlib
import hmac
import secrets
import sqlite3
import threading
import time
import uuid
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import IntEnum

from bibliograph.database import Database
from bibliograph.errors import Conflict, Forbidden, InvalidRequest, LoginFailed, NotFound, TooManyAttempts

SESSION_LIFETIME = 14 * 24 * 3600.0
"""Seconds after which an unused session ends"""

LOGIN_ATTEMPTS = 10
LOGIN_WINDOW = 300.0

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1


class Right(IntEnum):
    """What a user may do with a library. Each right includes the ones before it.

    The values are also those of the project roles viewer, editor and manager, and they are stored in the database.
    """

    VIEW = 1
    EDIT = 2
    MANAGE = 3


@dataclass(frozen=True)
class User:
    """A user. Administrators manage the installation, but reach libraries only through projects like everyone else."""

    id: str
    username: str
    name: str
    email: str
    is_admin: bool


@dataclass(frozen=True)
class Project:
    """A project: its members get access to its libraries."""

    id: str
    name: str


@dataclass(frozen=True)
class Group:
    """A group of users. Groups do not give access to anything yet."""

    id: str
    name: str


@dataclass(frozen=True)
class LibraryAccess:
    """A library together with the right that a user has to it."""

    id: str
    name: str
    right: Right


@dataclass(frozen=True)
class ExternalUser:
    """What a login provider knows about a user."""

    username: str
    name: str
    email: str = ""
    groups: Sequence[str] = ()


class LoginProvider(ABC):
    """Checks passwords of users who have none in Bibliograph, for example with an LDAP server."""

    @abstractmethod
    def authenticate(self, username: str, password: str) -> ExternalUser | None:
        """Return the user if the password is right, or None. Called in a thread, so it may block."""


def hash_password(password: str) -> str:
    """Hash a password with a random salt."""
    salt = secrets.token_bytes(16)
    return ":".join(base64.b64encode(part).decode() for part in (salt, _scrypt(password, salt)))


def verify_password(password: str, password_hash: str) -> bool:
    """Compare a password with the result of `hash_password`."""
    salt, expected = (base64.b64decode(part) for part in password_hash.split(":"))
    return hmac.compare_digest(_scrypt(password, salt), expected)


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, maxmem=2**26)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# Compared when there is no such user, so that the time of the answer does not show whether a name exists
_UNKNOWN_USER_HASH = hash_password("")


class LoginLimit:
    """Refuses further logins after too many failures with the same key. Counts in memory only."""

    def __init__(self, attempts: int = LOGIN_ATTEMPTS, window: float = LOGIN_WINDOW):
        self._attempts = attempts
        self._window = window
        self._failures: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        """Raise `TooManyAttempts` if the key is blocked at the moment."""
        now = time.monotonic()
        with self._lock:
            for other in list(self._failures):
                failures = self._failures[other]
                while failures and failures[0] <= now - self._window:
                    failures.popleft()
                if not failures:
                    del self._failures[other]
            if len(self._failures.get(key, ())) >= self._attempts:
                raise TooManyAttempts("Too many failed logins, please try again later")

    def failed(self, key: str) -> None:
        """Count a failure."""
        with self._lock:
            self._failures.setdefault(key, deque()).append(time.monotonic())

    def succeeded(self, key: str) -> None:
        """Forget the failures."""
        with self._lock:
            self._failures.pop(key, None)


class Access:
    """Users, sessions, groups and projects in `app.db`."""

    def __init__(self, database: Database, login_providers: Callable[[], Sequence[tuple[str, LoginProvider]]]):
        """
        Args:
            database: `app.db`
            login_providers: Returns the login providers of all active plugins, with the ID of the plugin
        """
        self._database = database
        self._login_providers = login_providers
        self._limit = LoginLimit()

    # Rights

    def libraries(self, user: User) -> list[LibraryAccess]:
        """All libraries the user can reach, with the highest right that a project gives, sorted by name.

        Every access check goes through this method. Rules that derive access from groups belong here.
        """
        with self._database.read() as connection:
            rows = connection.execute(
                """
                SELECT libraries.id, libraries.name,
                    MAX(CASE WHEN project_libraries.read_only THEN :view ELSE project_members.role END) AS right
                FROM project_members
                JOIN project_libraries USING (project_id)
                JOIN libraries ON libraries.id = project_libraries.library_id
                WHERE project_members.user_id = :user
                GROUP BY libraries.id
                ORDER BY libraries.name COLLATE NOCASE
                """,
                {"view": Right.VIEW, "user": user.id},
            ).fetchall()
        return [LibraryAccess(row["id"], row["name"], Right(row["right"])) for row in rows]

    def require(self, user: User, library_id: str, right: Right) -> LibraryAccess:
        """Return the library if the user has the right to it.

        Raises:
            NotFound: If the user cannot see the library, whether it exists or not
            Forbidden: If the user can see the library, but has not the right that is needed
        """
        access = next((library for library in self.libraries(user) if library.id == library_id), None)
        if access is None:
            raise NotFound("There is no such library")
        if access.right < right:
            raise Forbidden("You do not have the necessary right to this library")
        return access

    # Login

    def login(self, username: str, password: str, client: str) -> tuple[User, str]:
        """Check a password and start a session.

        Args:
            username: Name the user has entered
            password: Password the user has entered
            client: Address of the client, to limit failed logins

        Returns:
            The user and the token of the new session
        """
        key = f"{client} {username.casefold()}"
        self._limit.check(key)
        user = self._check_password(username, password)
        if user is None:
            self._limit.failed(key)
            raise LoginFailed
        self._limit.succeeded(key)
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self._database.write() as connection:
            connection.execute("DELETE FROM sessions WHERE last_used < ?", (now - SESSION_LIFETIME,))
            connection.execute("INSERT INTO sessions VALUES (?, ?, ?)", (_token_hash(token), user.id, now))
        return user, token

    def logout(self, token: str) -> None:
        """End a session."""
        with self._database.write() as connection:
            connection.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))

    def session_user(self, token: str) -> User | None:
        """The user of a session, or None if it has ended."""
        now = time.time()
        with self._database.read() as connection:
            row = connection.execute(
                "SELECT users.*, last_used FROM sessions JOIN users ON users.id = user_id "
                "WHERE token_hash = ? AND last_used >= ? AND is_active",
                (_token_hash(token), now - SESSION_LIFETIME),
            ).fetchone()
        if row is None:
            return None
        if row["last_used"] < now - 3600:
            with self._database.write() as connection:
                connection.execute("UPDATE sessions SET last_used = ? WHERE token_hash = ?", (now, _token_hash(token)))
        return _user(row)

    def _check_password(self, username: str, password: str) -> User | None:
        with self._database.read() as connection:
            row = connection.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if row is None or row["password_hash"] is None:
            verify_password(password, _UNKNOWN_USER_HASH)
        else:
            valid = verify_password(password, row["password_hash"])
            return _user(row) if valid and row["is_active"] else None
        if not password or (row is not None and not row["is_active"]):
            return None
        for plugin, provider in self._login_providers():
            # A provider cannot log in somebody whom another one vouches for
            if row is not None and row["provider"] != plugin:
                continue
            external = provider.authenticate(username, password)
            if external is not None:
                return self._store_external(plugin, external)
        return None

    def _store_external(self, provider: str, external: ExternalUser) -> User | None:
        """Create or update the user and the groups of the provider."""
        with self._database.write() as connection:
            row = connection.execute("SELECT * FROM users WHERE username = ?", (external.username,)).fetchone()
            if row is not None and (row["provider"] != provider or not row["is_active"]):
                return None
            user_id = row["id"] if row else _new_id()
            connection.execute(
                "INSERT INTO users (id, username, name, email, provider) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT (id) DO UPDATE SET name = excluded.name, email = excluded.email",
                (user_id, external.username, external.name, external.email, provider),
            )
            connection.execute(
                "DELETE FROM group_members WHERE user_id = ? AND group_id IN (SELECT id FROM groups WHERE provider = ?)",
                (user_id, provider),
            )
            for name in external.groups:
                connection.execute(
                    "INSERT INTO groups VALUES (?, ?, ?) ON CONFLICT (name) DO NOTHING", (_new_id(), name, provider)
                )
                connection.execute(
                    "INSERT INTO group_members SELECT id, ? FROM groups WHERE name = ? AND provider = ?",
                    (user_id, name, provider),
                )
            return _user(connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())

    # Users

    def users(self) -> list[User]:
        """All active users, sorted by name."""
        with self._database.read() as connection:
            rows = connection.execute("SELECT * FROM users WHERE is_active ORDER BY name COLLATE NOCASE").fetchall()
        return [_user(row) for row in rows]

    def find_user(self, username: str) -> User:
        """The active user with this login name."""
        with self._database.read() as connection:
            row = connection.execute("SELECT * FROM users WHERE username = ? AND is_active", (username,)).fetchone()
        if row is None:
            raise NotFound(f"There is no user '{username}'")
        return _user(row)

    def add_user(self, username: str, password: str, name: str = "", email: str = "", is_admin: bool = False) -> User:
        """Create a user with a password of their own."""
        username = _name(username)
        _password(password)
        user = User(_new_id(), username, name.strip() or username, email.strip(), is_admin)
        with self._database.write() as connection:
            _insert(
                connection,
                "INSERT INTO users (id, username, name, email, password_hash, is_admin) VALUES (?, ?, ?, ?, ?, ?)",
                (user.id, user.username, user.name, user.email, hash_password(password), is_admin),
                f"There is already a user '{username}'",
            )
        return user

    def set_password(self, user_id: str, password: str) -> None:
        """Change the password of a user and end all their sessions."""
        _password(password)
        with self._database.write() as connection:
            changed = connection.execute(
                "UPDATE users SET password_hash = ? WHERE id = ? AND provider IS NULL",
                (hash_password(password), user_id),
            )
            if not changed.rowcount:
                raise NotFound("There is no such user, or their password is kept elsewhere")
            connection.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))

    def deactivate_user(self, user_id: str) -> None:
        """Lock a user out. The record stays, because other data may refer to it."""
        with self._database.write() as connection:
            connection.execute("UPDATE users SET is_active = 0 WHERE id = ?", (user_id,))
            connection.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))

    # Groups

    def groups(self, user: User) -> list[Group]:
        """The groups of a user, sorted by name."""
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT groups.id, name FROM groups JOIN group_members ON group_id = groups.id WHERE user_id = ? ORDER BY name",
                (user.id,),
            ).fetchall()
        return [Group(row["id"], row["name"]) for row in rows]

    def add_group(self, name: str, user_ids: Sequence[str] = ()) -> Group:
        """Create a group whose members are entered by hand."""
        group = Group(_new_id(), _name(name))
        with self._database.write() as connection:
            _insert(
                connection,
                "INSERT INTO groups VALUES (?, ?, NULL)",
                (group.id, group.name),
                f"There is already a group '{name}'",
            )
            connection.executemany("INSERT INTO group_members VALUES (?, ?)", [(group.id, user) for user in user_ids])
        return group

    # Projects

    def projects(self) -> list[Project]:
        """All projects, sorted by name."""
        with self._database.read() as connection:
            rows = connection.execute("SELECT id, name FROM projects ORDER BY name COLLATE NOCASE").fetchall()
        return [Project(row["id"], row["name"]) for row in rows]

    def find_project(self, name: str) -> Project:
        """The project with this name."""
        project = next((project for project in self.projects() if project.name == name), None)
        if project is None:
            raise NotFound(f"There is no project '{name}'")
        return project

    def add_project(self, name: str) -> Project:
        """Create a project without members and libraries."""
        project = Project(_new_id(), _name(name))
        with self._database.write() as connection:
            _insert(
                connection,
                "INSERT INTO projects VALUES (?, ?)",
                (project.id, project.name),
                f"There is already a project '{name}'",
            )
        return project

    def delete_project(self, project_id: str) -> None:
        """Delete a project. Its libraries stay, but nobody can reach them through it any more."""
        with self._database.write() as connection:
            connection.execute("DELETE FROM projects WHERE id = ?", (project_id,))

    def set_member(self, project_id: str, user_id: str, role: Right | None) -> None:
        """Give a user a role in a project, or remove the user from it.

        Args:
            project_id: The project
            user_id: The user
            role: `VIEW` for viewers, `EDIT` for editors, `MANAGE` for managers, None to remove the user
        """
        with self._database.write() as connection:
            if role is None:
                connection.execute(
                    "DELETE FROM project_members WHERE project_id = ? AND user_id = ?", (project_id, user_id)
                )
                return
            _link(
                connection,
                "INSERT INTO project_members VALUES (?, ?, ?) "
                "ON CONFLICT (project_id, user_id) DO UPDATE SET role = excluded.role",
                (project_id, user_id, role),
            )

    def set_library(self, project_id: str, library_id: str, read_only: bool = False) -> None:
        """Add a library to a project, or change whether it is read-only there."""
        with self._database.write() as connection:
            _link(
                connection,
                "INSERT INTO project_libraries VALUES (?, ?, ?) "
                "ON CONFLICT (project_id, library_id) DO UPDATE SET read_only = excluded.read_only",
                (project_id, library_id, read_only),
            )

    def remove_library(self, project_id: str, library_id: str) -> None:
        """Take a library out of a project."""
        with self._database.write() as connection:
            connection.execute(
                "DELETE FROM project_libraries WHERE project_id = ? AND library_id = ?", (project_id, library_id)
            )

    def project_role(self, user: User, project_id: str) -> Right | None:
        """The role of a user in a project, or None if the user is not a member."""
        with self._database.read() as connection:
            row = connection.execute(
                "SELECT role FROM project_members WHERE project_id = ? AND user_id = ?", (project_id, user.id)
            ).fetchone()
        return Right(row["role"]) if row else None


def _user(row: sqlite3.Row) -> User:
    return User(row["id"], row["username"], row["name"], row["email"], bool(row["is_admin"]))


def _new_id() -> str:
    return uuid.uuid4().hex


def _name(value: str) -> str:
    value = value.strip()
    if not value:
        raise InvalidRequest("The name is empty")
    return value


def _password(value: str) -> None:
    if len(value) < 8:
        raise InvalidRequest("The password needs at least 8 characters")


def _insert(connection: sqlite3.Connection, statement: str, values: Sequence[str | bool], conflict: str) -> None:
    try:
        connection.execute(statement, values)
    except sqlite3.IntegrityError as error:
        raise Conflict(conflict) from error


def _link(connection: sqlite3.Connection, statement: str, values: Sequence[str | int]) -> None:
    try:
        connection.execute(statement, values)
    except sqlite3.IntegrityError as error:
        raise NotFound("One of the two does not exist") from error
