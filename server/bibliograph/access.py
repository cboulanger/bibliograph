"""Users, groups, projects, and who may do what with a library."""

import base64
import hashlib
import hmac
import json
import secrets
import sqlite3
import threading
import time
import uuid
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import IntEnum

from bibliograph.database import Database
from bibliograph.errors import (
    Conflict,
    Forbidden,
    InvalidRequest,
    LoginFailed,
    NotFound,
    NotLoggedIn,
    TooManyAttempts,
    WaitingForApproval,
)

MAX_WAITING = 200
"""How many accounts can wait for approval, so that nobody fills the list of the administrators"""
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1


class Right(IntEnum):
    """What a user may do with a library. Each right includes the ones before it.

    The values are also those of the project roles viewer, editor and manager, and they are stored in the database.
    """

    VISIT = 0
    """To read what a library shows to everybody. It is no role, and comes from `PublicAccess` only"""
    VIEW = 1
    EDIT = 2
    MANAGE = 3


@dataclass(frozen=True)
class User:
    """A user. Administrators manage the installation, but reach the content of libraries only as everyone else does."""

    id: str
    username: str
    name: str
    email: str
    is_admin: bool

    @property
    def is_visitor(self) -> bool:
        """Whether this stands for everybody without an account. Store nothing for visitors."""
        return not self.id


VISITOR = User("", "", "", "", is_admin=False)
"""Whoever reads without an account, see `PublicAccess`"""


@dataclass(frozen=True)
class Account:
    """What administrators see of a user, who can be locked out."""

    user: User
    is_active: bool
    provider: str | None
    """ID of the plugin that checks the password, None if the password is stored here"""
    may_create: bool = False
    """Whether the user may create libraries. Administrators always may"""
    is_waiting: bool = False
    """Whether the user has created the account, and no administrator has approved it yet. Then it is not active"""


@dataclass(frozen=True)
class Member:
    """A user in a project, or one with whom a library is shared."""

    user: User
    role: Right


@dataclass(frozen=True)
class ProjectLibrary:
    """A library in a project."""

    id: str
    name: str
    read_only: bool


@dataclass(frozen=True)
class Project:
    """A project: its members get access to its libraries."""

    id: str
    name: str


ADMINISTRATION = "administration"
"""ID of the group with the libraries that only administrators can open. It is shown like a project, but is none"""
OWN = "own"
"""The same for the libraries that belong to the user"""
SHARED = "shared"
"""The same for those that others have shared with the user"""


@dataclass(frozen=True)
class ProjectAccess:
    """A project of a user, with the libraries that the user can reach through it."""

    id: str
    name: str
    libraries: Sequence[str]
    """IDs, sorted by the names of the libraries"""


@dataclass(frozen=True)
class Group:
    """A group of users. Groups do not give access to anything yet."""

    id: str
    name: str
    provider: str | None = None
    """ID of the plugin that keeps the members up to date, None if they are entered by hand"""


@dataclass(frozen=True)
class LibraryAccess:
    """A library together with the right that a user has to it."""

    id: str
    name: str
    right: Right
    owner: User | None = None
    """To whom it belongs. None if there is no owner, or if the user can only visit the library"""
    is_shared: bool = False
    """Whether it is shared with single users"""


@dataclass(frozen=True)
class ExternalUser:
    """What a login provider knows about a user."""

    username: str
    name: str
    email: str = ""
    groups: Sequence[str] = ()


@dataclass(frozen=True)
class Identity:
    """Who somebody is at another web site, see `ExternalLogin`."""

    subject: str
    """Identifies the account there, and never changes, such as a number"""
    name: str
    """Only to show it, because it can change"""


@dataclass(frozen=True)
class ConnectedAccount:
    """An account at another web site that belongs to a user."""

    identity: Identity
    since: float
    """Seconds since 1970"""


class LoginProvider(ABC):
    """Checks passwords of users who have none in Bibliograph, for example with an LDAP server."""

    @abstractmethod
    def authenticate(self, username: str, password: str) -> ExternalUser | None:
        """Return the user if the password is right, or None. Called in a thread, so it may block."""


@dataclass(frozen=True)
class Guest:
    """A user who has come without a password, see `GuestLogin`."""

    user: User
    last_used: float | None
    """When the guest was here last, as seconds since 1970. None if no session is left, so that the guest cannot return"""


class GuestLogin(ABC):
    """Lets everybody in who can reach the server, each as a new user. Its methods run in threads, so they may block."""

    @abstractmethod
    def notice(self) -> dict[str, str]:
        """What visitors should know before they come in, as plain text by language. It appears on the login page."""

    @abstractmethod
    def admit(self, client: str) -> ExternalUser:
        """Return a user to create, or raise an error with the reason why there cannot be another one.

        No two calls overlap, and the user of the last one exists already.

        Args:
            client: Address of the visitor
        """

    @abstractmethod
    def count_upload(self, user: User, size: int) -> None:
        """Called before each request with a content. Raises an error if the guest may not send so much."""


@dataclass(frozen=True)
class Released:
    """What a public library shows besides its items and folders."""

    notes: bool = False
    files: bool = False
    """The attachments"""


@dataclass(frozen=True)
class PublicPage:
    """How the application presents itself to visitors."""

    title: str
    text: str = ""
    """Plain text"""
    imprint: str = ""
    privacy: str = ""
    """Addresses of pages. Empty: there is none"""
    offers_login: bool = True
    """Whether visitors see where to log in"""


class PublicAccess(ABC):
    """Lets everybody read some libraries without an account. Its methods run in threads, so they may block."""

    @abstractmethod
    def page(self) -> PublicPage:
        """What visitors see around the libraries."""

    @abstractmethod
    def libraries(self) -> Mapping[str, Released]:
        """The libraries that are open to everybody, by their IDs. The core leaves out those for administrators only."""

    @abstractmethod
    def plugins(self) -> Collection[str]:
        """IDs of the plugins that work for visitors. Those that they need, and those that always do, need no mention."""

    @abstractmethod
    def count(self, client: str, *, is_work: bool) -> None:
        """Called before each request of a visitor. Raises `TooManyAttempts` if there were too many.

        Args:
            client: Address of the visitor
            is_work: Whether the server has to make something, such as citations or a file
        """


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


@dataclass(frozen=True)
class LoginRules:
    """What administrators can set for logins and sessions."""

    session_lifetime: float
    """Seconds after which an unused session ends"""
    attempts: int
    """Failed logins with the same name and address until further ones are refused"""
    window: float
    """Seconds after which a failed login no longer counts"""


class LoginLimit:
    """Refuses further logins after too many failures with the same key. Counts in memory only."""

    def __init__(self, rules: Callable[[], LoginRules]):
        self._rules = rules
        self._failures: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        """Raise `TooManyAttempts` if the key is blocked at the moment."""
        rules = self._rules()
        now = time.monotonic()
        with self._lock:
            for other in list(self._failures):
                failures = self._failures[other]
                while failures and failures[0] <= now - rules.window:
                    failures.popleft()
                if not failures:
                    del self._failures[other]
            if len(self._failures.get(key, ())) >= rules.attempts:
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

    def __init__(
        self,
        database: Database,
        login_providers: Callable[[], Sequence[tuple[str, LoginProvider]]],
        rules: Callable[[], LoginRules],
        guest_logins: Callable[[], Sequence[tuple[str, GuestLogin]]] = list,
        user_deleted: Callable[[User], None] = lambda user: None,
        public_access: Callable[[], Sequence[tuple[str, PublicAccess]]] = list,
        new_users_create: Callable[[], bool] = lambda: False,
    ):
        """
        Args:
            database: `app.db`
            login_providers: Returns the login providers of all active plugins, with the ID of the plugin
            rules: Returns the present rules for logins and sessions
            guest_logins: Like `login_providers`, for guests. Only the first one is used
            user_deleted: Called with a user who was deleted
            public_access: Like `guest_logins`, for reading without an account
            new_users_create: Returns whether users who are added now may create libraries. Guests never may
        """
        self._database = database
        self._login_providers = login_providers
        self._rules = rules
        self._guest_logins = guest_logins
        self._user_deleted = user_deleted
        self._public_access = public_access
        self._new_users_create = new_users_create
        self._limit = LoginLimit(rules)
        self._guest_lock = threading.Lock()

    # Rights

    def libraries(self, user: User, *, public: bool = False) -> list[LibraryAccess]:
        """All libraries the user can reach, sorted by name, with the highest right that the user has in any way: as the
        owner, because the library is shared with the user, or through a project.

        Every access check goes through this method. Rules that derive access from groups belong here, and in
        `projects_of()`, which tells the client where to show the libraries.

        Args:
            user: Whose libraries. For `VISITOR`, these are the public ones
            public: Whether to add the public libraries that do not belong to the user, with the right `VISIT`
        """
        if user.is_visitor:
            return self.public_libraries()
        with self._database.read() as connection:
            rows = connection.execute(
                """
                WITH given (library_id, role) AS (
                    SELECT library_id, CASE WHEN read_only THEN :view ELSE role END
                    FROM project_members JOIN project_libraries USING (project_id) WHERE user_id = :user
                    UNION ALL
                    SELECT library_id, role FROM library_people WHERE user_id = :user
                    UNION ALL
                    SELECT id, :manage FROM libraries WHERE owner = :user
                )
                SELECT libraries.id AS library, libraries.name AS library_name, MAX(role) AS role, users.*,
                    EXISTS (SELECT 1 FROM library_people WHERE library_id = libraries.id) AS is_shared
                FROM given
                JOIN libraries ON libraries.id = given.library_id
                LEFT JOIN users ON users.id = libraries.owner
                WHERE NOT admin_only
                GROUP BY libraries.id
                """,
                {"view": Right.VIEW, "manage": Right.MANAGE, "user": user.id},
            ).fetchall()
        found = [
            LibraryAccess(
                row["library"],
                row["library_name"],
                Right(row["role"]),
                _user(row) if row["id"] else None,
                bool(row["is_shared"]),
            )
            for row in rows
        ]
        found += self._admin_libraries(user)
        if public:
            own = {library.id for library in found}
            found += [library for library in self.public_libraries() if library.id not in own]
        return sorted(found, key=lambda library: library.name.casefold())

    def public_access(self) -> PublicAccess | None:
        """Lets visitors in, if a plugin does this."""
        provided = self._public_access()
        return provided[0][1] if provided else None

    def public_libraries(self) -> list[LibraryAccess]:
        """The libraries that everybody can read, sorted by name."""
        public = self.public_access()
        released = public.libraries() if public else {}
        if not released:
            return []
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT id, name FROM libraries WHERE NOT admin_only ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [LibraryAccess(row["id"], row["name"], Right.VISIT) for row in rows if row["id"] in released]

    def released(self, user: User, library_id: str) -> Released | None:
        """What a library shows to somebody who can only visit it. None: the user is a member, or the library is not public.

        Raises:
            NotLoggedIn: If a visitor cannot open the library, whether it exists or not
        """
        access = next((each for each in self.libraries(user, public=True) if each.id == library_id), None)
        if access is None and user.is_visitor:
            raise NotLoggedIn
        if access is None or access.right is not Right.VISIT:
            return None
        public = self.public_access()
        # If it was closed at this moment, nothing more than the items is shown
        return (public.libraries() if public else {}).get(library_id, Released())

    def _admin_libraries(self, user: User) -> list[LibraryAccess]:
        """The libraries that only administrators can open. They manage them."""
        if not user.is_admin:
            return []
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT id, name FROM libraries WHERE admin_only ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [LibraryAccess(row["id"], row["name"], Right.MANAGE) for row in rows]

    def projects_of(self, user: User) -> list[ProjectAccess]:
        """The projects of a user, sorted by name, also those without libraries. Together they have all `libraries()`.

        `OWN` and `SHARED` come first, if there are such libraries. `OWN` is also there without any if the user may create
        libraries. Administrators have one more at the end,
        `ADMINISTRATION`, if there are libraries that only they can open.
        """
        may_create = self.may_create(user)
        with self._database.read() as connection:
            direct = [
                (group, [row["id"] for row in connection.execute(statement, (user.id,))])
                for group, statement in (
                    (
                        ProjectAccess(OWN, "My libraries", ()),
                        "SELECT id FROM libraries WHERE owner = ? AND NOT admin_only ORDER BY name COLLATE NOCASE, id",
                    ),
                    (
                        ProjectAccess(SHARED, "Shared with me", ()),
                        "SELECT id FROM library_people JOIN libraries ON id = library_id WHERE user_id = ? ORDER BY name COLLATE NOCASE, id",
                    ),
                )
            ]
            rows = connection.execute(
                """
                SELECT projects.id, projects.name, libraries.id AS library
                FROM project_members
                JOIN projects ON projects.id = project_members.project_id
                LEFT JOIN project_libraries ON project_libraries.project_id = projects.id
                LEFT JOIN libraries ON libraries.id = project_libraries.library_id
                WHERE project_members.user_id = ?
                ORDER BY projects.name COLLATE NOCASE, projects.id, libraries.name COLLATE NOCASE
                """,
                (user.id,),
            ).fetchall()
        found: dict[str, tuple[str, list[str]]] = {}
        for row in rows:
            _, libraries = found.setdefault(row["id"], (row["name"], []))
            if row["library"] is not None:
                libraries.append(row["library"])
        projects = [
            replace(group, libraries=libraries)
            for group, libraries in direct
            if libraries or (group.id == OWN and may_create)
        ]
        projects += [ProjectAccess(project, name, libraries) for project, (name, libraries) in found.items()]
        own = [library.id for library in self._admin_libraries(user)]
        return [*projects, ProjectAccess(ADMINISTRATION, "Administration", own)] if own else projects

    def require(self, user: User, library_id: str, right: Right) -> LibraryAccess:
        """Return the library if the user has the right to it.

        Raises:
            NotFound: If the user cannot see the library, whether it exists or not
            NotLoggedIn: The same for a visitor. It can be a user whose session has ended
            Forbidden: If the user can see the library, but has not the right that is needed
        """
        access = next((library for library in self.libraries(user, public=True) if library.id == library_id), None)
        if access is None:
            raise NotLoggedIn if user.is_visitor else NotFound("There is no such library")
        if access.right < right:
            raise Forbidden("You do not have the necessary right to this library")
        return access

    # Owners of libraries, and people with whom they share them

    def owner(self, library_id: str) -> User | None:
        """To whom a library belongs, also if this user is locked out. None if there is no owner."""
        with self._database.read() as connection:
            row = connection.execute(
                "SELECT users.* FROM libraries JOIN users ON users.id = owner WHERE libraries.id = ?", (library_id,)
            ).fetchone()
        return _user(row) if row else None

    def set_owner(self, library_id: str, user_id: str | None) -> None:
        """Hand a library over to another user, or take it from its owner. The previous owner can still manage it."""
        with self._database.write() as connection:
            _sharable(connection, library_id)
            before = connection.execute("SELECT owner FROM libraries WHERE id = ?", (library_id,)).fetchone()["owner"]
            if before == user_id:
                return
            _link(connection, "UPDATE libraries SET owner = ? WHERE id = ?", (user_id, library_id))
            connection.execute("DELETE FROM library_people WHERE library_id = ? AND user_id = ?", (library_id, user_id))
            if before is not None:
                connection.execute("INSERT INTO library_people VALUES (?, ?, ?)", (library_id, before, Right.MANAGE))

    def people(self, library_id: str) -> list[Member]:
        """With whom a library is shared, sorted by name. This leaves out the owner and those who reach it through projects."""
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT users.*, role FROM library_people JOIN users ON users.id = user_id "
                "WHERE library_id = ? ORDER BY name COLLATE NOCASE",
                (library_id,),
            ).fetchall()
        return [Member(_user(row), Right(row["role"])) for row in rows]

    def share(self, library_id: str, user_id: str, right: Right | None) -> None:
        """Give a user a right to a library, or take it away.

        Args:
            library_id: The library
            user_id: The user, who is not the owner
            right: `VIEW`, `EDIT` or `MANAGE`, None to share it no longer
        """
        with self._database.write() as connection:
            _sharable(connection, library_id)
            if right is None:
                connection.execute(
                    "DELETE FROM library_people WHERE library_id = ? AND user_id = ?", (library_id, user_id)
                )
                return
            if connection.execute(
                "SELECT 1 FROM libraries WHERE id = ? AND owner = ?", (library_id, user_id)
            ).fetchone():
                raise InvalidRequest("The library belongs to this user")
            _link(
                connection,
                "INSERT INTO library_people VALUES (?, ?, ?) "
                "ON CONFLICT (library_id, user_id) DO UPDATE SET role = excluded.role",
                (library_id, user_id, right),
            )

    def may_create(self, user: User) -> bool:
        """Whether the user may create libraries."""
        if user.is_visitor or self.is_guest(user):
            return False
        with self._database.read() as connection:
            row = connection.execute("SELECT may_create, is_admin FROM users WHERE id = ?", (user.id,)).fetchone()
        return row is not None and bool(row["may_create"] or row["is_admin"])

    def require_creator(self, user: User) -> None:
        """Raise `Forbidden` if the user may not create libraries."""
        if not self.may_create(user):
            raise Forbidden("You may not create libraries. An administrator can allow it")

    def projects_with(self, library_id: str) -> list[Project]:
        """The projects that have a library, sorted by name."""
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT id, name FROM projects JOIN project_libraries ON project_id = id "
                "WHERE library_id = ? ORDER BY name COLLATE NOCASE",
                (library_id,),
            ).fetchall()
        return [Project(row["id"], row["name"]) for row in rows]

    def is_guest(self, user: User) -> bool:
        """Whether the user has come without an account, see `GuestLogin`. Guests share nothing."""
        providers = [plugin for plugin, _ in self._guest_logins()]
        if not providers:
            return False
        with self._database.read() as connection:
            row = connection.execute("SELECT provider FROM users WHERE id = ?", (user.id,)).fetchone()
        return row is not None and row["provider"] in providers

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
        with self._database.write() as connection:
            return user, self._start_session(connection, user)

    def _start_session(self, connection: sqlite3.Connection, user: User) -> str:
        """Return the token of a new session."""
        token = secrets.token_urlsafe(32)
        now = time.time()
        connection.execute("DELETE FROM sessions WHERE last_used < ?", (now - self._rules().session_lifetime,))
        connection.execute("INSERT INTO sessions VALUES (?, ?, ?)", (_token_hash(token), user.id, now))
        return token

    # Accounts at other web sites

    def login_external(self, provider: str, identity: Identity) -> tuple[User, str] | None:
        """Start a session for the user who is connected with an account at another site.

        Args:
            provider: ID of the plugin that has confirmed the identity
            identity: Who it is there

        Returns:
            The user and the token of the new session, or None if nobody is connected
        """
        with self._database.write() as connection:
            row = connection.execute(
                "SELECT users.* FROM users JOIN connected_accounts ON user_id = users.id "
                "WHERE connected_accounts.provider = ? AND subject = ?",
                (provider, identity.subject),
            ).fetchone()
            if row is None:
                return None
            _check_external(row)
            connection.execute(
                "UPDATE connected_accounts SET name = ? WHERE provider = ? AND subject = ?",
                (identity.name, provider, identity.subject),
            )
            return _user(row), self._start_session(connection, _user(row))

    def register_external(
        self, provider: str, identity: Identity, username: str, name: str, email: str, *, needs_approval: bool
    ) -> tuple[User, str | None]:
        """Create a user who logs in with an account at another site. It is a normal user, but has no password at first.

        Args:
            provider: ID of the plugin that has confirmed the identity
            identity: Who it is there
            username: Chosen by the user
            name: The same
            email: The same, can be empty
            needs_approval: Whether the user can log in only after `activate_user()`

        Returns:
            The user and the token of a new session, or None instead of it if the user has to wait
        """
        username = _name(username)
        name = name.strip() or username
        email = email.strip()
        if not all(text.isprintable() for text in (username, name, email)):
            raise InvalidRequest("Names cannot contain such characters")
        user = User(_new_id(), username, name, email, is_admin=False)
        with self._database.write() as connection:
            if connection.execute(
                "SELECT 1 FROM connected_accounts WHERE provider = ? AND subject = ?", (provider, identity.subject)
            ).fetchone():
                raise Conflict("Another user is connected with this account already")
            waiting = connection.execute("SELECT COUNT(*) AS number FROM users WHERE is_waiting").fetchone()["number"]
            if needs_approval and waiting >= MAX_WAITING:
                raise TooManyAttempts("Too many new users are waiting for approval, please try again later")
            _insert(
                connection,
                "INSERT INTO users (id, username, name, email, may_create, is_active, is_waiting) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (user.id, username, name, email, self._new_users_create(), not needs_approval, needs_approval),
                f"There is already a user '{username}'. Please choose another user name",
            )
            connection.execute(
                "INSERT INTO connected_accounts VALUES (?, ?, ?, ?, ?)",
                (provider, identity.subject, user.id, identity.name, time.time()),
            )
            return user, None if needs_approval else self._start_session(connection, user)

    def may_connect(self, user: User) -> bool:
        """Whether the user can log in with an account at another site."""
        with self._database.read() as connection:
            row = connection.execute("SELECT * FROM users WHERE id = ?", (user.id,)).fetchone()
        try:
            _check_external(row)
        except Forbidden:
            return False
        return True

    def connect(self, user: User, provider: str, identity: Identity, *, for_login: bool = True) -> None:
        """Connect a user with an account at another site.

        Call this only if the user is logged in, or has just entered the password.

        Args:
            user: The user
            provider: ID of the plugin that has confirmed the identity
            identity: Who it is there
            for_login: Whether the user can log in with this account from now on, see `ExternalLogin`. Not everybody may do
                so. Otherwise, Bibliograph only knows that the account belongs to the user
        """
        with self._database.write() as connection:
            if for_login:
                _check_external(connection.execute("SELECT * FROM users WHERE id = ?", (user.id,)).fetchone())
            row = connection.execute(
                "SELECT user_id FROM connected_accounts WHERE provider = ? AND subject = ?",
                (provider, identity.subject),
            ).fetchone()
            if row is not None and row["user_id"] != user.id:
                raise Conflict("Another user is connected with this account already")
            connection.execute(
                "DELETE FROM connected_accounts WHERE provider = ? AND user_id = ?",
                (provider, user.id),
            )
            connection.execute(
                "INSERT INTO connected_accounts VALUES (?, ?, ?, ?, ?)",
                (provider, identity.subject, user.id, identity.name, time.time()),
            )

    def connected_account(self, user: User, provider: str) -> ConnectedAccount | None:
        """The account of a user at another site."""
        with self._database.read() as connection:
            row = connection.execute(
                "SELECT * FROM connected_accounts WHERE provider = ? AND user_id = ?", (provider, user.id)
            ).fetchone()
        return ConnectedAccount(Identity(row["subject"], row["name"]), row["since"]) if row else None

    def connected_accounts(self, provider: str) -> dict[str, Identity]:
        """The accounts of all users at another site, by the IDs of the users."""
        with self._database.read() as connection:
            rows = connection.execute("SELECT * FROM connected_accounts WHERE provider = ?", (provider,)).fetchall()
        return {row["user_id"]: Identity(row["subject"], row["name"]) for row in rows}

    def disconnect(self, user: User, provider: str, *, for_login: bool = True) -> None:
        """Forget the other account of a user. Nothing happens if there is none.

        Args:
            user: The user
            provider: ID of the plugin for the other site
            for_login: Whether the user can log in with this account, and so needs a password without it
        """
        with self._database.write() as connection:
            row = connection.execute("SELECT password_hash FROM users WHERE id = ?", (user.id,)).fetchone()
            if for_login and (row is None or row["password_hash"] is None):
                raise InvalidRequest("Please set a password first. Without one, you could not log in any more")
            connection.execute("DELETE FROM connected_accounts WHERE provider = ? AND user_id = ?", (provider, user.id))

    # Guests

    def guest_notice(self) -> dict[str, str] | None:
        """What visitors without an account should know, by language, or None if they cannot come in."""
        logins = self._guest_logins()
        return logins[0][1].notice() if logins else None

    def login_guest(self, client: str) -> tuple[User, str]:
        """Create a guest and start a session.

        Args:
            client: Address of the visitor

        Returns:
            The user and the token of the new session
        """
        logins = self._guest_logins()
        if not logins:
            raise Forbidden("This server has no access without an account")
        plugin, login = logins[0]
        with self._guest_lock:
            new = login.admit(client)
            user = User(_new_id(), new.username, new.name, new.email, is_admin=False)
            with self._database.write() as connection:
                _insert(
                    connection,
                    "INSERT INTO users (id, username, name, email, provider) VALUES (?, ?, ?, ?, ?)",
                    (user.id, user.username, user.name, user.email, plugin),
                    f"There is already a user '{user.username}'",
                )
                # At once, because a guest without a session may be deleted
                return user, self._start_session(connection, user)

    def guests(self, provider: str) -> list[Guest]:
        """The guests of a plugin, except those whom somebody has made administrators."""
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT users.*, MAX(last_used) AS last_used FROM users LEFT JOIN sessions ON user_id = users.id "
                "WHERE provider = ? AND NOT is_admin GROUP BY users.id",
                (provider,),
            ).fetchall()
        return [Guest(_user(row), row["last_used"]) for row in rows]

    def count_upload(self, user: User, size: int) -> None:
        """Raise an error if the user is a guest and may not send so much."""
        logins = dict(self._guest_logins())
        if not logins:
            return
        with self._database.read() as connection:
            row = connection.execute("SELECT provider FROM users WHERE id = ?", (user.id,)).fetchone()
        if row is not None and row["provider"] in logins:
            logins[row["provider"]].count_upload(user, size)

    def logout(self, token: str) -> None:
        """End a session."""
        with self._database.write() as connection:
            connection.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))

    def session_user(self, token: str, *, extended: Callable[[], None] | None = None) -> User | None:
        """The user of a session, or None if it has ended.

        Args:
            token: The token of the session
            extended: Use of the session extends it, at most once per hour. This is called then, to extend the cookie too.
                Without it, the session is only looked up
        """
        now = time.time()
        with self._database.read() as connection:
            row = connection.execute(
                "SELECT users.*, last_used FROM sessions JOIN users ON users.id = user_id "
                "WHERE token_hash = ? AND last_used >= ? AND is_active",
                (_token_hash(token), now - self._rules().session_lifetime),
            ).fetchone()
        if row is None:
            return None
        if extended and row["last_used"] < now - 3600:
            with self._database.write() as connection:
                connection.execute("UPDATE sessions SET last_used = ? WHERE token_hash = ?", (now, _token_hash(token)))
            extended()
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
                "INSERT INTO users (id, username, name, email, provider, may_create) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (id) DO UPDATE SET name = excluded.name, email = excluded.email",
                (user_id, external.username, external.name, external.email, provider, self._new_users_create()),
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

    def accounts(self) -> list[Account]:
        """All users, including those who are locked out, sorted by name."""
        with self._database.read() as connection:
            rows = connection.execute("SELECT * FROM users ORDER BY name COLLATE NOCASE").fetchall()
        return [
            Account(
                _user(row),
                bool(row["is_active"]),
                row["provider"],
                bool(row["may_create"]),
                bool(row["is_waiting"]),
            )
            for row in rows
        ]

    def update_user(self, user_id: str, name: str, email: str, is_admin: bool, may_create: bool | None = None) -> None:
        """Change what is known about a user, and what the user may do. None leaves the last one as it is."""
        with self._database.write() as connection:
            changed = connection.execute(
                "UPDATE users SET name = ?, email = ?, is_admin = ?, may_create = COALESCE(?, may_create) WHERE id = ?",
                (_name(name), email.strip(), is_admin, may_create, user_id),
            )
            if not changed.rowcount:
                raise NotFound("There is no such user")

    def find_user(self, username: str) -> User:
        """The active user with this login name."""
        with self._database.read() as connection:
            row = connection.execute("SELECT * FROM users WHERE username = ? AND is_active", (username,)).fetchone()
        if row is None:
            raise NotFound(f"There is no user '{username}'")
        return _user(row)

    def find_users(self, ids: Iterable[str]) -> dict[str, User]:
        """Users by their IDs, including those who are locked out. Unknown ones are left out."""
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT * FROM users WHERE id IN (SELECT value FROM json_each(?))", (json.dumps(sorted(set(ids))),)
            ).fetchall()
        return {row["id"]: _user(row) for row in rows}

    def add_user(self, username: str, password: str, name: str = "", email: str = "", is_admin: bool = False) -> User:
        """Create a user with a password of their own."""
        username = _name(username)
        _password(password)
        user = User(_new_id(), username, name.strip() or username, email.strip(), is_admin)
        with self._database.write() as connection:
            _insert(
                connection,
                "INSERT INTO users (id, username, name, email, password_hash, is_admin, may_create) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    user.id,
                    user.username,
                    user.name,
                    user.email,
                    hash_password(password),
                    is_admin,
                    self._new_users_create(),
                ),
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

    def change_password(self, user: User, old: str, new: str) -> None:
        """Change the password at the wish of the user, who has to know the old one. This ends all their sessions."""
        key = f"password {user.id}"
        self._limit.check(key)
        with self._database.read() as connection:
            row = connection.execute("SELECT password_hash FROM users WHERE id = ?", (user.id,)).fetchone()
        if row is None or row["password_hash"] is None:
            raise InvalidRequest("Your password is not kept in Bibliograph")
        if not verify_password(old, row["password_hash"]):
            self._limit.failed(key)
            raise InvalidRequest("The old password is wrong")
        self._limit.succeeded(key)
        self.set_password(user.id, new)

    def has_password(self, user: User) -> bool | None:
        """Whether the user has a password here. None if it is kept elsewhere, so that there cannot be one."""
        with self._database.read() as connection:
            row = connection.execute("SELECT password_hash, provider FROM users WHERE id = ?", (user.id,)).fetchone()
        return None if row is None or row["provider"] is not None else row["password_hash"] is not None

    def set_first_password(self, user: User, password: str) -> None:
        """Give a user a password who has none yet, because of an account at another site. All sessions go on."""
        _password(password)
        with self._database.write() as connection:
            changed = connection.execute(
                "UPDATE users SET password_hash = ? WHERE id = ? AND provider IS NULL AND password_hash IS NULL",
                (hash_password(password), user.id),
            )
            if not changed.rowcount:
                raise InvalidRequest("You have a password already")

    def activate_user(self, user_id: str) -> None:
        """Let a user in, who was locked out or has waited for approval."""
        with self._database.write() as connection:
            connection.execute("UPDATE users SET is_active = 1, is_waiting = 0 WHERE id = ?", (user_id,))

    def delete_user(self, user_id: str) -> None:
        """Delete a user with all rights, sessions and secrets. Plugins delete their data when they receive `UserDeleted`.

        For people whose name others may still want to see, use `deactivate_user`.
        """
        with self._database.write() as connection:
            row = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                raise NotFound("There is no such user")
            connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
        self._user_deleted(_user(row))

    def deactivate_user(self, user_id: str) -> None:
        """Lock a user out. The record stays, because other data may refer to it."""
        with self._database.write() as connection:
            connection.execute("UPDATE users SET is_active = 0, is_waiting = 0 WHERE id = ?", (user_id,))
            connection.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))

    # Groups

    def groups(self, user: User) -> list[Group]:
        """The groups of a user, sorted by name."""
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT groups.id, name, provider FROM groups JOIN group_members ON group_id = groups.id WHERE user_id = ? ORDER BY name",
                (user.id,),
            ).fetchall()
        return [Group(row["id"], row["name"], row["provider"]) for row in rows]

    def all_groups(self) -> list[tuple[Group, list[User]]]:
        """All groups with their members, sorted by name."""
        with self._database.read() as connection:
            groups = connection.execute("SELECT * FROM groups ORDER BY name COLLATE NOCASE").fetchall()
            members = connection.execute(
                "SELECT group_id, users.* FROM group_members JOIN users ON users.id = user_id ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [
            (
                Group(group["id"], group["name"], group["provider"]),
                [_user(row) for row in members if row["group_id"] == group["id"]],
            )
            for group in groups
        ]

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

    def rename_group(self, group_id: str, name: str) -> None:
        """Rename a group whose members are entered by hand."""
        with self._database.write() as connection:
            _own_group(connection, group_id)
            _insert(
                connection,
                "UPDATE groups SET name = ? WHERE id = ?",
                (_name(name), group_id),
                f"There is already a group '{name}'",
            )

    def set_group_member(self, group_id: str, user_id: str, is_member: bool) -> None:
        """Add a user to a group whose members are entered by hand, or remove the user from it."""
        with self._database.write() as connection:
            _own_group(connection, group_id)
            if is_member:
                _link(
                    connection,
                    "INSERT INTO group_members VALUES (?, ?) ON CONFLICT (group_id, user_id) DO NOTHING",
                    (group_id, user_id),
                )
            else:
                connection.execute("DELETE FROM group_members WHERE group_id = ? AND user_id = ?", (group_id, user_id))

    def delete_group(self, group_id: str) -> None:
        """Delete a group whose members are entered by hand."""
        with self._database.write() as connection:
            _own_group(connection, group_id)
            connection.execute("DELETE FROM groups WHERE id = ?", (group_id,))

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

    def rename_project(self, project_id: str, name: str) -> None:
        """Rename a project."""
        with self._database.write() as connection:
            _insert(
                connection,
                "UPDATE projects SET name = ? WHERE id = ?",
                (_name(name), project_id),
                f"There is already a project '{name}'",
            )

    def members(self, project_id: str) -> list[Member]:
        """The members of a project, sorted by name."""
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT users.*, role FROM project_members JOIN users ON users.id = user_id "
                "WHERE project_id = ? ORDER BY name COLLATE NOCASE",
                (project_id,),
            ).fetchall()
        return [Member(_user(row), Right(row["role"])) for row in rows]

    def project_libraries(self, project_id: str) -> list[ProjectLibrary]:
        """The libraries of a project, sorted by name."""
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT id, name, read_only FROM project_libraries JOIN libraries ON libraries.id = library_id "
                "WHERE project_id = ? ORDER BY name COLLATE NOCASE",
                (project_id,),
            ).fetchall()
        return [ProjectLibrary(row["id"], row["name"], bool(row["read_only"])) for row in rows]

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
            row = connection.execute("SELECT admin_only FROM libraries WHERE id = ?", (library_id,)).fetchone()
            if row and row["admin_only"]:
                raise InvalidRequest("Only administrators can open this library, so it cannot belong to a project")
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


def _sharable(connection: sqlite3.Connection, library_id: str) -> None:
    row = connection.execute("SELECT admin_only FROM libraries WHERE id = ?", (library_id,)).fetchone()
    if row is None:
        raise NotFound("There is no such library")
    if row["admin_only"]:
        raise InvalidRequest("Only administrators can open this library, so it has no owner and cannot be shared")


def _own_group(connection: sqlite3.Connection, group_id: str) -> None:
    row = connection.execute("SELECT provider FROM groups WHERE id = ?", (group_id,)).fetchone()
    if row is None:
        raise NotFound("There is no such group")
    if row["provider"] is not None:
        raise Conflict("This group is kept up to date by another system")


def _new_id() -> str:
    return uuid.uuid4().hex


def _name(value: str) -> str:
    value = value.strip()
    if not value:
        raise InvalidRequest("The name is empty")
    return value


def _check_external(row: sqlite3.Row | None) -> None:
    """Raise an error if this user cannot log in with an account at another site."""
    if row is not None and row["is_waiting"]:
        raise WaitingForApproval
    if row is None or not row["is_active"]:
        raise Forbidden("Your account is locked. Please ask an administrator")
    if row["is_admin"]:
        raise Forbidden("Administrators can log in only with their password")
    if row["provider"] is not None:
        raise Forbidden("Your password is kept in another system. Please log in with it")


def _password(value: str) -> None:
    if len(value) < 8:
        raise InvalidRequest("The password needs at least 8 characters")


def _insert(connection: sqlite3.Connection, statement: str, values: Sequence[str | bool], conflict: str) -> None:
    try:
        connection.execute(statement, values)
    except sqlite3.IntegrityError as error:
        raise Conflict(conflict) from error


def _link(connection: sqlite3.Connection, statement: str, values: Sequence[str | int | None]) -> None:
    try:
        connection.execute(statement, values)
    except sqlite3.IntegrityError as error:
        raise NotFound("One of the two does not exist") from error
