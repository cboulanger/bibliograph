"""Logging in at another web site that confirms who somebody is. Whose account that is, only the core decides."""

import secrets
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum

from fastapi import Request, Response
from fastapi.responses import RedirectResponse

from bibliograph.access import Access, Identity, User
from bibliograph.errors import (
    BibliographError,
    Forbidden,
    InvalidRequest,
    NotFound,
    TooManyAttempts,
    WaitingForApproval,
)
from bibliograph.limits import RateLimit

COOKIE = "bibliograph_identity"
COOKIE_PATH = "/"
LIFETIME = 600.0
"""Seconds in which somebody can say whose account it is"""
WAITING = 500
"""How many can do so at the same time. The oldest ones are forgotten"""
STARTS_PER_HOUR = 200
"""From one network address, which a whole institution may share"""
NEW_USERS_PER_HOUR = 20
"""The same for new accounts, for example in a course"""

LoginAnswer = Callable[[Identity | str], Response]
"""Receives who the user is, or why this is not known, and returns what the browser gets. Call it once"""


class NewUsers(Enum):
    """Whether somebody who has no account here can create one."""

    REFUSED = "refused"
    AFTER_APPROVAL = "after_approval"
    """An administrator has to let the user in"""
    AT_ONCE = "at_once"


class ExternalLogin(ABC):
    """Lets users log in at another web site. Its methods run in threads, so they may block.

    Users connect their account once with the one at the other site, after they have entered their password. The same names
    or email addresses never connect anything.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Name of the other site, as in "Sign in with Zotero"."""

    @abstractmethod
    def is_open(self) -> bool:
        """Whether users can log in this way at the moment."""

    def new_users(self) -> NewUsers:
        """Whether others can create an account after they have logged in there. The core creates it, as a normal one."""
        return NewUsers.REFUSED

    @abstractmethod
    def begin(self, request: Request, response: Response, answer: LoginAnswer) -> str:
        """Prepare the way to the other site.

        Args:
            request: The request of the browser
            response: Can get a cookie that recognizes the browser when it returns. Its `SameSite` has to be `lax`, because
                the other site sends it back
            answer: Call it in the route to which the browser returns, and return the result there

        Returns:
            The address of the page to open
        """


@dataclass(frozen=True)
class Arrival:
    """Somebody has come back from the other site, and has no session yet."""

    provider: str
    """ID of the plugin"""
    identity: Identity | None
    """Who it is, if the account is not connected yet"""
    problem: str = ""
    """Why the login has failed"""
    is_waiting: bool = False
    """An administrator has to approve the account first"""
    until: float = field(default_factory=lambda: time.monotonic() + LIFETIME)


class ExternalLogins:
    """Leads users to other sites, and decides what happens when they return."""

    def __init__(
        self,
        access: Access,
        logins: Callable[[], Sequence[tuple[str, ExternalLogin]]],
        set_session_cookie: Callable[[Response, str], None],
        secure_cookies: bool,
    ):
        """
        Args:
            access: The users
            logins: Returns what the active plugins offer, with their IDs
            set_session_cookie: Begins a session in the browser
            secure_cookies: Whether cookies are only for HTTPS
        """
        self._access = access
        self._logins = logins
        self._set_session_cookie = set_session_cookie
        self._secure_cookies = secure_cookies
        self._starts = RateLimit(3600.0)
        self._registrations = RateLimit(3600.0)
        self._lock = threading.Lock()
        self._arrivals: dict[str, Arrival] = {}

    def open(self) -> list[tuple[str, str]]:
        """IDs and names of the ways to log in."""
        return [(plugin, login.name) for plugin, login in self._logins() if login.is_open()]

    def name_of(self, provider: str) -> str:
        """Name of the other site."""
        return next((login.name for plugin, login in self._logins() if plugin == provider), provider)

    def begin(self, provider: str, request: Request, response: Response, client: str, back: str) -> str:
        """Prepare a login.

        Args:
            provider: ID of the plugin
            request: The request of the browser
            response: Gets cookies
            client: Address of the browser, to limit how often this happens
            back: The part of the address after the `#` to return to, with this character, or empty

        Returns:
            The address of the page to open
        """
        login = next((login for plugin, login in self._logins() if plugin == provider and login.is_open()), None)
        if login is None:
            raise NotFound("Nobody can log in this way")
        if not self._starts.count(client, STARTS_PER_HOUR):
            raise TooManyAttempts("Too many logins from your network, please try again later")
        if back and not (back.startswith("#") and back.isascii() and back.isprintable()):
            raise InvalidRequest("This is not a part of an address")
        return login.begin(request, response, lambda found: self._receive(provider, found, back))

    def arrival(self, request: Request) -> Arrival | None:
        """Who has come back in this browser without having a session."""
        self._forget_old()
        return self._arrivals.get(request.cookies.get(COOKIE, ""))

    def connect(self, request: Request, user: User) -> None:
        """Connect the account of a user, who has just entered the password, with who has come back."""
        arrival = self.arrival(request)
        if arrival is None or arrival.identity is None:
            raise InvalidRequest("It took too long. Please begin again")
        self._access.connect(user, arrival.provider, arrival.identity)

    def new_users(self, provider: str) -> NewUsers:
        """Whether those who come back from the other site can create an account."""
        login = next((login for plugin, login in self._logins() if plugin == provider and login.is_open()), None)
        return login.new_users() if login else NewUsers.REFUSED

    def register(self, request: Request, client: str, username: str, name: str, email: str) -> tuple[User, str | None]:
        """Create an account for who has come back.

        Returns:
            The user and the token of the new session, or None instead of it if an administrator has to approve the user
        """
        arrival = self.arrival(request)
        if arrival is None or arrival.identity is None:
            raise InvalidRequest("It took too long. Please begin again")
        rule = self.new_users(arrival.provider)
        if rule is NewUsers.REFUSED:
            raise Forbidden("An administrator has to create your account")
        if not self._registrations.count(client, NEW_USERS_PER_HOUR):
            raise TooManyAttempts("Too many new users from your network, please try again later")
        user, session = self._access.register_external(
            arrival.provider,
            arrival.identity,
            username,
            name,
            email,
            needs_approval=rule is NewUsers.AFTER_APPROVAL,
        )
        if session is None:
            with self._lock:
                self._arrivals[request.cookies[COOKIE]] = replace(arrival, identity=None, is_waiting=True)
        return user, session

    def forget(self, request: Request, response: Response) -> None:
        """The user is logged in, or does not want to connect anything."""
        token = request.cookies.get(COOKIE)
        if token:
            with self._lock:
                self._arrivals.pop(token, None)
            response.delete_cookie(
                COOKIE, path=COOKIE_PATH, httponly=True, samesite="strict", secure=self._secure_cookies
            )

    def _receive(self, provider: str, found: Identity | str, back: str) -> Response:
        # Relative to the address of a plugin with two parts, because the application can be below a path
        response = RedirectResponse(f"../{back}", status_code=303, headers={"Cache-Control": "no-store"})
        if isinstance(found, str):
            return self._keep(response, Arrival(provider, None, found))
        if provider not in [plugin for plugin, _ in self.open()]:
            return self._keep(response, Arrival(provider, None, "Nobody can log in this way any more"))
        try:
            session = self._access.login_external(provider, found)
        except WaitingForApproval:
            return self._keep(response, Arrival(provider, None, is_waiting=True))
        except BibliographError as error:
            return self._keep(response, Arrival(provider, None, error.message))
        if session is None:
            return self._keep(response, Arrival(provider, found))
        self._set_session_cookie(response, session[1])
        return response

    def _keep(self, response: Response, arrival: Arrival) -> Response:
        """The page that opens now asks for it with the session."""
        token = secrets.token_urlsafe(32)
        self._forget_old()
        with self._lock:
            self._arrivals[token] = arrival
        response.set_cookie(
            COOKIE,
            token,
            max_age=int(LIFETIME),
            path=COOKIE_PATH,
            httponly=True,
            samesite="strict",
            secure=self._secure_cookies,
        )
        return response

    def _forget_old(self) -> None:
        now = time.monotonic()
        with self._lock:
            valid = [(token, each) for token, each in self._arrivals.items() if each.until > now]
            self._arrivals = dict(valid[-WAITING:])
