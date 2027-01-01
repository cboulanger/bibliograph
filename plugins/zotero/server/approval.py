"""Requests that users approve on the web site of Zotero, from the first click to their return."""

import html
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlsplit

from bibliograph.plugin_api import (
    Access,
    BibliographError,
    ClientEvent,
    InvalidRequest,
    NotFound,
    PluginContext,
    User,
)
from fastapi import Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from zotero_replica import Identity, KeyRequest, ReplicaError, Token

from .errors import translated
from .registration import CALLBACK, Registrar

LIFETIME = 600.0
"""Seconds that a user has"""
LIMIT = 500
"""Requests at the same time. The oldest ones are forgotten"""
COOKIE = "bibliograph_zotero_"
"""Beginning of the name. The rest is the ID of the request"""


class Started(BaseModel):
    """A request that the user has to approve."""

    id: str
    address: str
    """The page to open"""


class Progress(BaseModel):
    """What has become of a request."""

    state: Literal["waiting", "done", "question", "failed"] = "waiting"
    """`question`: the user has to decide here whether to go on"""
    message: str = ""
    """What went wrong"""
    username: str = ""
    """In Zotero"""
    user_id: int = 0
    libraries: list[str] = []
    """For a question: the names of the libraries that would stop working"""


class Answered(ClientEvent, name="zotero.answered"):
    """Something has become of a request. Sent to the user who has started it."""

    owner: str = Field(exclude=True)
    id: str

    def visible_to(self, user: User, access: Access) -> bool:
        return user.id == self.owner


@dataclass
class Handler:
    """What to do with the answer of Zotero. The functions may raise a `BibliographError`."""

    finish: Callable[[Identity], Progress] = lambda identity: Progress(
        state="done", username=identity.username, user_id=identity.user_id
    )
    accept: Callable[[Identity], Progress] | None = None
    """After a question"""
    discard: Callable[[Identity], None] = lambda identity: None
    """The user has not accepted, or has not answered the question"""
    respond: Callable[[Identity | str], Response] | None = None
    """Instead of the others, if the user has not opened a second window: receives who the user is, or what went wrong, and
    returns what the browser gets"""


@dataclass
class _Pending:
    id: str
    user: User | None
    token: Token
    handler: Handler
    browser: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    """Proves that the answer arrives in the browser in which the request was started"""
    until: float = field(default_factory=lambda: time.monotonic() + LIFETIME)
    is_used: bool = False
    identity: Identity | None = None
    progress: Progress = field(default_factory=Progress)


class Approvals:
    """Sends users to Zotero, and receives them again.

    Requests are kept in memory: after a restart of the server, users have to begin again.
    """

    def __init__(self, context: PluginContext, registrar: Registrar):
        self._context = context
        self._registrar = registrar
        self._lock = threading.Lock()
        self._pending: dict[str, _Pending] = {}

    def begin(
        self, request: Request, response: Response, user: User | None, handler: Handler, key: KeyRequest | None
    ) -> Started:
        """Prepare a request.

        Args:
            request: The request of the browser
            response: Gets a cookie. The one of the session does not arrive when Zotero sends the user back
            user: Who wants this. None: nobody is logged in yet
            handler: What to do with the answer
            key: The key to create, or None to ask only who the user is
        """
        oauth = self._registrar.oauth()
        address = self._registrar.read().address
        _check_origin(request.headers.get("origin"), address)
        with translated():
            token = oauth.begin(f"{address}{CALLBACK}")
        pending = _Pending(secrets.token_hex(8), user, token, handler)
        self._forget_old()
        with self._lock:
            self._pending[pending.id] = pending
        parts = urlsplit(address)
        response.set_cookie(
            f"{COOKIE}{pending.id}",
            pending.browser,
            max_age=int(LIFETIME),
            path=f"{parts.path}{CALLBACK}",
            httponly=True,
            samesite="lax",
            secure=parts.scheme == "https",
        )
        return Started(id=pending.id, address=oauth.address(token, key))

    def receive(self, request: Request, token: str, verifier: str) -> Response:
        """The user comes back from Zotero. Each request can be answered once."""
        german = request.headers.get("accept-language", "").lower().startswith("de")
        self._forget_old()
        with self._lock:
            pending = next((each for each in self._pending.values() if each.token.value == token), None)
            cookie = request.cookies.get(f"{COOKIE}{pending.id}", "") if pending else ""
            if pending is None or pending.is_used or not secrets.compare_digest(pending.browser, cookie):
                pending = None
            else:
                pending.is_used = True
        if pending is None:
            return _page(_TOO_LATE[german], german=german, status=400)
        path = f"{urlsplit(self._registrar.read().address).path}{CALLBACK}"
        page = self._answer(pending, verifier, german=german)
        page.delete_cookie(f"{COOKIE}{pending.id}", path=path)
        return page

    def _answer(self, pending: _Pending, verifier: str, *, german: bool) -> Response:
        if pending.handler.respond:
            with self._lock:
                self._pending.pop(pending.id, None)
            try:
                with translated():
                    found: Identity | str = self._registrar.oauth().finish(pending.token, verifier)
            except BibliographError as error:
                found = error.message
            return pending.handler.respond(found)
        progress = self._finish(pending, verifier)
        if pending.user:
            self._context.emit(Answered(owner=pending.user.id, id=pending.id))
        if progress.state == "failed":
            return _page(progress.message, german=german, status=400)
        return _page(_DONE[german], german=german, closes=True)

    def _finish(self, pending: _Pending, verifier: str) -> Progress:
        try:
            with translated():
                pending.identity = self._registrar.oauth().finish(pending.token, verifier)
            progress = pending.handler.finish(pending.identity)
        except BibliographError as error:
            self._discard(pending)
            progress = Progress(state="failed", message=error.message)
        pending.progress = progress
        with self._lock:
            is_wanted = pending.id in self._pending
        if progress.state == "question" and not is_wanted:
            self._discard(pending)
        return progress

    def progress(self, request_id: str, user: User) -> Progress:
        """What has become of a request of the user."""
        self._forget_old()
        return self._of(request_id, user).progress

    def accept(self, request_id: str, user: User) -> Progress:
        """Go on after a question."""
        pending = self._of(request_id, user)
        with self._lock:
            identity, pending.identity = pending.identity, None
        if pending.progress.state != "question" or identity is None or pending.handler.accept is None:
            raise InvalidRequest("There is nothing to decide")
        try:
            pending.progress = pending.handler.accept(identity)
        except BibliographError:
            pending.identity = identity
            raise
        return pending.progress

    def cancel(self, request_id: str, user: User) -> None:
        """Forget a request. If Zotero answers later, nothing happens."""
        try:
            pending = self._of(request_id, user)
        except NotFound:
            return
        with self._lock:
            self._pending.pop(request_id, None)
        self._drop(pending)

    def stop(self) -> None:
        """Forget all requests."""
        with self._lock:
            pending, self._pending = list(self._pending.values()), {}
        for each in pending:
            self._drop(each)

    def _of(self, request_id: str, user: User) -> _Pending:
        pending = self._pending.get(request_id)
        if pending is None or pending.user is None or pending.user.id != user.id:
            raise NotFound("The request to Zotero is too old. Please try again")
        return pending

    def _forget_old(self) -> None:
        with self._lock:
            old = [each for each in self._pending.values() if each.until < time.monotonic()]
            old += [each for each in list(self._pending.values())[:-LIMIT] if each not in old]
            for each in old:
                del self._pending[each.id]
        for each in old:
            self._drop(each)

    def _drop(self, pending: _Pending) -> None:
        if pending.progress.state == "question":
            self._discard(pending)

    def _discard(self, pending: _Pending) -> None:
        with self._lock:
            identity, pending.identity = pending.identity, None
        if identity is None:
            return
        try:
            pending.handler.discard(identity)
        except (BibliographError, ReplicaError) as error:
            self._context.logger.warning("A new key could not be deleted at Zotero: %s", error)


def _check_origin(origin: str | None, address: str) -> None:
    """Browsers send cookies only to the address where they have got them."""
    parts = urlsplit(address)
    if origin and origin != f"{parts.scheme}://{parts.netloc}":
        raise InvalidRequest(f"Please open Bibliograph at {address}. Only this address is registered at Zotero")


_DONE = {
    False: "Zotero has answered. You can close this window and go on in Bibliograph.",
    True: "Zotero hat geantwortet. Sie können dieses Fenster schließen und in Bibliograph weitermachen.",
}
_TOO_LATE = {
    False: "This request is too old, or was started in another browser. Please start again in Bibliograph.",
    True: "Diese Anfrage ist zu alt oder wurde in einem anderen Browser begonnen. Bitte beginnen Sie in Bibliograph neu.",
}


def _page(text: str, *, german: bool, status: int = 200, closes: bool = False) -> HTMLResponse:
    """What the second window shows after Zotero."""
    script = "<script>window.close()</script>" if closes else '<p><a href="../">Bibliograph</a></p>'
    content = f"""<!DOCTYPE html>
<html lang="{"de" if german else "en"}">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<meta name="color-scheme" content="light dark">
<title>Bibliograph</title>
<style>body {{ font: 16px/1.5 system-ui, sans-serif; max-width: 32em; margin: 20vh auto; padding: 0 1em }}</style>
<h1>Bibliograph</h1>
<p>{html.escape(text)}</p>
{script}
</html>"""
    return HTMLResponse(content, status, {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
