"""Signing in to Bibliograph with an account at Zotero. Whose account that is, the core decides."""

from typing import Literal

import zotero_replica
from bibliograph.plugin_api import (
    ExternalLogin,
    Identity,
    InvalidRequest,
    LoginAnswer,
    NewUsers,
    PluginContext,
    User,
    VisitResponder,
)
from fastapi import Request, Response
from pydantic import BaseModel, Field

from .approval import Approvals, Handler, Progress
from .connecting import KEY, Connector
from .registration import Registrar, WhoMaySignIn


class Connected(BaseModel):
    """The account at Zotero with which a user signs in."""

    username: str
    user_id: str
    since: float
    """Seconds since 1970"""


class ZoteroAccount(BaseModel):
    """What a user of Bibliograph has to do with Zotero."""

    sign_in: Literal["possible", "closed", "refused"]
    """`closed`: an administrator has not allowed it. `refused`: not for this user"""
    connected: Connected | None
    has_password: bool
    """Without a password, the user needs one before the account can be disconnected"""
    may_create: bool
    """Whether the user can use a key, because the user may create libraries"""
    has_key: bool
    key_libraries: list[str]
    """Names of the libraries that use the key"""


class Disconnection(BaseModel):
    """What is necessary to disconnect the account."""

    password: str = Field(default="", max_length=1000, repr=False)
    """A new password, for users who have none"""


class SignIn(ExternalLogin):
    """Lets users sign in with Zotero."""

    name = "Zotero"

    def __init__(self, context: PluginContext, registrar: Registrar, approvals: Approvals, connector: Connector):
        self._context = context
        self._registrar = registrar
        self._approvals = approvals
        self._connector = connector

    def is_open(self) -> bool:
        """Whether the server is registered, and an administrator allows it."""
        return self._registrar.is_complete() and self._registrar.read().sign_in is not WhoMaySignIn.NOBODY

    def new_users(self) -> NewUsers:
        """What an administrator has chosen in the registration."""
        return {
            WhoMaySignIn.AFTER_APPROVAL: NewUsers.AFTER_APPROVAL,
            WhoMaySignIn.EVERYBODY: NewUsers.AT_ONCE,
        }.get(self._registrar.read().sign_in, NewUsers.REFUSED)

    def begin(self, request: Request, response: Response, answer: LoginAnswer) -> str:
        """Ask Zotero who the user is. This creates no key."""

        def respond(found: zotero_replica.Identity | str) -> Response:
            return answer(found if isinstance(found, str) else _identity(found))

        return self._approvals.request(request, response, None, VisitResponder(respond), None).address

    def account(self, user: User) -> ZoteroAccount:
        """What the window of the user shows."""
        access = self._context.access
        found = access.connected_account(user, self._context.plugin_id)
        return ZoteroAccount(
            sign_in="closed" if not self.is_open() else "possible" if access.may_connect(user) else "refused",
            connected=Connected(username=found.identity.name, user_id=found.identity.subject, since=found.since)
            if found
            else None,
            has_password=access.has_password(user) is True,
            may_create=access.may_create(user),
            has_key=self._context.secrets.find(KEY, user) is not None,
            key_libraries=self._connector.libraries_with_key_of(user),
        )

    def connection_handler(self, user: User) -> Handler:
        """Connects the account of a user who is logged in."""
        if not self.is_open():
            raise InvalidRequest("Nobody can sign in with Zotero at the moment")

        def finish(found: zotero_replica.Identity) -> Progress:
            self._context.access.connect(user, self._context.plugin_id, _identity(found))
            return Progress(state="done", username=found.username, user_id=found.user_id)

        return Handler(finish)


def _identity(found: zotero_replica.Identity) -> Identity:
    return Identity(subject=str(found.user_id), name=found.username)
