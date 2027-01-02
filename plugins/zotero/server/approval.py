"""Requests that users approve on the web site of Zotero, from the first click to their return."""

from bibliograph.plugin_api import (
    Access,
    ClientEvent,
    PluginContext,
    SiteVisits,
    User,
    VisitHandler,
    VisitProgress,
    VisitResponder,
    VisitStarted,
    check_origin,
)
from fastapi import Request, Response
from pydantic import Field
from zotero_replica import Identity, KeyRequest

from .errors import translated
from .registration import CALLBACK, Registrar


class Progress(VisitProgress):
    """What has become of a request."""

    username: str = ""
    """In Zotero"""
    user_id: int = 0
    libraries: list[str] = []
    """For a question: the names of the libraries that would stop working"""


Handler = VisitHandler[Identity, Progress]
"""What to do with the answer of Zotero"""


class Answered(ClientEvent, name="zotero.answered"):
    """Something has become of a request. Sent to the user who has started it."""

    owner: str = Field(exclude=True)
    id: str

    def visible_to(self, user: User, access: Access) -> bool:
        return user.id == self.owner


class Approvals(SiteVisits[Identity, Progress]):
    """Sends users to Zotero, and receives them again."""

    def __init__(self, context: PluginContext, registrar: Registrar):
        super().__init__(
            "Zotero", CALLBACK, Progress, lambda user, visit: context.emit(Answered(owner=user.id, id=visit))
        )
        self._registrar = registrar

    def request(
        self,
        request: Request,
        response: Response,
        user: User | None,
        handler: Handler | VisitResponder[Identity],
        key: KeyRequest | None,
    ) -> VisitStarted:
        """Prepare a request.

        Args:
            request: The request of the browser
            response: Gets a cookie
            user: Who wants this. None: nobody is logged in yet
            handler: What to do with the answer
            key: The key to create, or None to ask only who the user is
        """
        oauth = self._registrar.oauth()
        address = self._registrar.read().address
        check_origin(request.headers.get("origin"), address, "Zotero")
        with translated():
            token = oauth.begin(f"{address}{CALLBACK}")

        def ask(verifier: str) -> Identity:
            with translated():
                return self._registrar.oauth().finish(token, verifier)

        return self.begin(
            request,
            response,
            user,
            handler,
            address=address,
            page=oauth.address(token, key),
            key=token.value,
            ask=ask,
        )


def whoever() -> Handler:
    """Only tells who the user is at Zotero."""
    return VisitHandler(lambda found: Progress(state="done", username=found.username, user_id=found.user_id))
