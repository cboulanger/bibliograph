"""Visits of users to other web sites that send them back with an answer, as OAuth does."""

import html
import logging
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlsplit

from fastapi import Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from bibliograph.access import User
from bibliograph.errors import BibliographError, InvalidRequest, NotFound

logger = logging.getLogger(__name__)

LIFETIME = 600.0
"""Seconds that a user has"""
LIMIT = 500
"""Visits at the same time. The oldest ones are forgotten"""


class VisitStarted(BaseModel):
    """A visit that the browser can begin now."""

    id: str
    address: str
    """The page to open"""


class VisitProgress(BaseModel):
    """What has become of a visit. A plugin can add fields with defaults."""

    state: Literal["waiting", "done", "question", "failed"] = "waiting"
    """`question`: the user has to decide here whether to go on"""
    message: str = ""
    """What went wrong"""


@dataclass
class VisitHandler[Found, Progress: VisitProgress]:
    """What to do with what the site says. The functions may raise a `BibliographError`."""

    finish: Callable[[Found], Progress]
    accept: Callable[[Found], Progress] | None = None
    """After a question"""
    discard: Callable[[Found], None] = lambda found: None
    """The user has not accepted, or has not answered the question"""


@dataclass
class VisitResponder[Found]:
    """Instead of a handler, if the user has not opened a second window."""

    respond: Callable[[Found | str], Response]
    """Receives what the site says, or what went wrong, and returns what the browser gets"""


@dataclass
class _Visit[Found, Progress: VisitProgress]:
    id: str
    user: User | None
    key: str
    ask: Callable[[str], Found]
    handler: VisitHandler[Found, Progress] | VisitResponder[Found]
    progress: Progress
    browser: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    """Proves that the answer arrives in the browser in which the visit has begun"""
    until: float = field(default_factory=lambda: time.monotonic() + LIFETIME)
    is_used: bool = False
    found: Found | None = None


class SiteVisits[Found, Progress: VisitProgress]:
    """Sends users to another web site, and receives them again. `Found` is what the site says in the end.

    Visits are kept in memory: after a restart of the server, users have to begin again.
    """

    def __init__(
        self,
        site: str,
        callback: str,
        progress: Callable[[], Progress],
        changed: Callable[[User, str], None],
    ):
        """
        Args:
            site: Name of the other site, for messages
            callback: Path of the route to which it sends users, below the address of this installation. Begins with the ID
                of the plugin, such as `/zotero/callback`
            progress: Creates the progress of a new visit
            changed: Called with a user and the ID of a visit after the site has answered. Emit an event for the client
        """
        self._site = site
        self._callback = callback
        self._cookie = f"bibliograph_{callback.split('/')[1]}_"
        self._new_progress = progress
        self._changed = changed
        self._lock = threading.Lock()
        self._visits: dict[str, _Visit[Found, Progress]] = {}

    def begin(
        self,
        request: Request,
        response: Response,
        user: User | None,
        handler: VisitHandler[Found, Progress] | VisitResponder[Found],
        *,
        address: str,
        page: str,
        key: str,
        ask: Callable[[str], Found],
    ) -> VisitStarted:
        """Prepare a visit.

        Args:
            request: The request of the browser
            response: Gets a cookie. The one of the session does not arrive when the site sends the user back
            user: Who wants this. None: nobody is logged in yet
            handler: What to do with the answer
            address: The one of this installation that the site knows, see `own_address()`
            page: The page of the site to open
            key: What the site sends back to tell which visit it is, such as the state in OAuth 2. Nobody must be able to
                guess it
            ask: Receives the code that the browser brings back, and asks the site what it means
        """
        check_origin(request.headers.get("origin"), address, self._site)
        visit = _Visit(secrets.token_hex(8), user, key, ask, handler, self._new_progress())
        self._forget_old()
        with self._lock:
            self._visits[visit.id] = visit
        response.set_cookie(
            f"{self._cookie}{visit.id}",
            visit.browser,
            max_age=int(LIFETIME),
            path=f"{urlsplit(address).path}{self._callback}",
            httponly=True,
            samesite="lax",
            secure=urlsplit(address).scheme == "https",
        )
        return VisitStarted(id=visit.id, address=page)

    def receive(self, request: Request, key: str, code: str, *, address: str) -> Response:
        """The user comes back. Call this in the route for the callback. Each visit ends once."""
        german = request.headers.get("accept-language", "").lower().startswith("de")
        self._forget_old()
        with self._lock:
            visit = next((each for each in self._visits.values() if each.key == key), None)
            cookie = request.cookies.get(f"{self._cookie}{visit.id}", "") if visit else ""
            if visit is None or visit.is_used or not secrets.compare_digest(visit.browser, cookie):
                visit = None
            else:
                visit.is_used = True
        if visit is None:
            return _page(_TOO_LATE[german], german=german, status=400)
        page = self._answer(visit, code, german=german)
        page.delete_cookie(f"{self._cookie}{visit.id}", path=f"{urlsplit(address).path}{self._callback}")
        return page

    def _answer(self, visit: _Visit[Found, Progress], code: str, *, german: bool) -> Response:
        if isinstance(visit.handler, VisitResponder):
            with self._lock:
                self._visits.pop(visit.id, None)
            try:
                found: Found | str = visit.ask(code)
            except BibliographError as error:
                found = error.message
            return visit.handler.respond(found)
        progress = self._finish(visit, visit.handler, code)
        if visit.user:
            self._changed(visit.user, visit.id)
        if progress.state == "failed":
            return _page(progress.message, german=german, status=400)
        return _page(_DONE[german].format(site=self._site), german=german, closes=True)

    def _finish(self, visit: _Visit[Found, Progress], handler: VisitHandler[Found, Progress], code: str) -> Progress:
        try:
            visit.found = visit.ask(code)
            progress = handler.finish(visit.found)
        except BibliographError as error:
            self._discard(visit)
            progress = self._new_progress().model_copy(update={"state": "failed", "message": error.message})
        visit.progress = progress
        with self._lock:
            is_wanted = visit.id in self._visits
        if progress.state == "question" and not is_wanted:
            self._discard(visit)
        return progress

    def progress(self, visit_id: str, user: User) -> Progress:
        """What has become of a visit of the user."""
        self._forget_old()
        return self._of(visit_id, user).progress

    def accept(self, visit_id: str, user: User) -> Progress:
        """Go on after a question."""
        visit = self._of(visit_id, user)
        with self._lock:
            found, visit.found = visit.found, None
        handler = visit.handler
        if (
            visit.progress.state != "question"
            or found is None
            or isinstance(handler, VisitResponder)
            or not handler.accept
        ):
            raise InvalidRequest("There is nothing to decide")
        try:
            visit.progress = handler.accept(found)
        except BibliographError:
            visit.found = found
            raise
        return visit.progress

    def cancel(self, visit_id: str, user: User) -> None:
        """Forget a visit. If the site answers later, nothing happens."""
        try:
            visit = self._of(visit_id, user)
        except NotFound:
            return
        with self._lock:
            self._visits.pop(visit_id, None)
        self._drop(visit)

    def stop(self) -> None:
        """Forget all visits."""
        with self._lock:
            visits, self._visits = list(self._visits.values()), {}
        for each in visits:
            self._drop(each)

    def _of(self, visit_id: str, user: User) -> _Visit[Found, Progress]:
        visit = self._visits.get(visit_id)
        if visit is None or visit.user is None or visit.user.id != user.id:
            raise NotFound(f"The request to {self._site} is too old. Please try again")
        return visit

    def _forget_old(self) -> None:
        with self._lock:
            old = [each for each in self._visits.values() if each.until < time.monotonic()]
            old += [each for each in list(self._visits.values())[:-LIMIT] if each not in old]
            for each in old:
                del self._visits[each.id]
        for each in old:
            self._drop(each)

    def _drop(self, visit: _Visit[Found, Progress]) -> None:
        if visit.progress.state == "question":
            self._discard(visit)

    def _discard(self, visit: _Visit[Found, Progress]) -> None:
        with self._lock:
            found, visit.found = visit.found, None
        if found is None or isinstance(visit.handler, VisitResponder):
            return
        try:
            visit.handler.discard(found)
        except BibliographError as error:
            logger.warning("What %s has sent could not be undone: %s", self._site, error)


def own_address(text: str) -> str:
    """The address of this installation in its usual form, as users enter it, without a slash at the end.

    Raises:
        InvalidRequest: If no site could send anybody there safely
    """
    text = text.strip().rstrip("/")
    try:
        parts = urlsplit(text)
        host, _ = parts.hostname, parts.port
    except ValueError as error:
        raise InvalidRequest("This is not an address on the web") from error
    is_plain = text.isascii() and text.isprintable() and " " not in text and '"' not in text and ";" not in text
    if not host or not is_plain or parts.query or parts.fragment or parts.username is not None:
        raise InvalidRequest("This is not an address on the web")
    is_here = host in ("localhost", "127.0.0.1", "::1")
    if parts.scheme != "https" and not (parts.scheme == "http" and is_here):
        raise InvalidRequest("The address has to start with https://, except on your own computer")
    return text


def check_origin(origin: str | None, address: str, site: str) -> None:
    """Browsers send cookies only to the address where they have got them."""
    parts = urlsplit(address)
    if origin and origin != f"{parts.scheme}://{parts.netloc}":
        raise InvalidRequest(f"Please open Bibliograph at {address}. Only this address is registered at {site}")


_DONE = {
    False: "{site} has answered. You can close this window and go on in Bibliograph.",
    True: "{site} hat geantwortet. Sie können dieses Fenster schließen und in Bibliograph weitermachen.",
}
_TOO_LATE = {
    False: "This request is too old, or was started in another browser. Please start again in Bibliograph.",
    True: "Diese Anfrage ist zu alt oder wurde in einem anderen Browser begonnen. Bitte beginnen Sie in Bibliograph neu.",
}


def _page(text: str, *, german: bool, status: int = 200, closes: bool = False) -> HTMLResponse:
    """What the second window shows at the end."""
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
