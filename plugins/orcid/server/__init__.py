"""Adds ORCID to the authority files with which names can be linked, and lets users connect their account with their iD."""

from collections.abc import Iterable, Mapping, Sequence
from typing import Annotated

from bibliograph.plugin_api import (
    AuthoritySource,
    AuthoritySources,
    CurrentUser,
    NamesChanged,
    PeopleFacts,
    Permission,
    PluginSettings,
    SecretChanged,
    Statement,
    VisitProgress,
    VisitStarted,
    delete,
    get,
    on,
    on_start,
    post,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from fastapi import Query, Request, Response

from .accounts import CALLBACK, SECRET, Accounts, OrcidAccount
from .lookup import Orcid


class Plugin(BasePlugin, AuthoritySources, PeopleFacts):
    """The server side of the plugin."""

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """The registration at ORCID. Only connecting accounts needs it."""
        self._accounts = Accounts(self.context)
        return self._accounts.settings

    @provides(AuthoritySources)
    def sources(self) -> AuthoritySources:
        """The plugin `authorities` asks for them."""
        self._orcid = Orcid(self.context.web("ORCID", "https://pub.orcid.org/v3.0"))
        return self

    def authority_sources(self) -> Sequence[AuthoritySource]:
        """The only one."""
        return (self._orcid,)

    @provides(PeopleFacts)
    def people(self) -> PeopleFacts:
        """The knowledge graph asks which authors are users."""
        return self

    def facts(self, addresses: Mapping[str, str]) -> Iterable[Statement]:
        """Link the iDs of users, which are also those of authors, with the users."""
        return self._accounts.facts(addresses)

    @on_start
    def start(self) -> None:
        """Let all libraries ask for the names that they need."""
        self.context.emit(NamesChanged())

    @on(SecretChanged)
    def notice_secret(self, event: SecretChanged) -> None:
        """With the secret, the registration is complete."""
        if event.service == f"{self.context.plugin_id}.{SECRET}":
            self._accounts.announce()

    # Routes

    @get("/account")
    def account(self, user: CurrentUser) -> OrcidAccount:
        """The ORCID iD of the user."""
        return self._accounts.read(user)

    @delete("/account", status_code=204)
    def disconnect(self, user: CurrentUser) -> None:
        """Forget the ORCID iD of the user."""
        self._accounts.disconnect(user)

    @post("/visits")
    def begin_visit(self, user: CurrentUser, request: Request, response: Response) -> VisitStarted:
        """Ask ORCID who the user is."""
        return self._accounts.begin(request, response, user)

    @get("/visits/{visit}")
    def visit_progress(self, visit: str, user: CurrentUser) -> VisitProgress:
        """Whether the user has agreed at ORCID."""
        return self._accounts.progress(visit, user)

    @delete("/visits/{visit}", status_code=204)
    def cancel_visit(self, visit: str, user: CurrentUser) -> None:
        """Do not wait for ORCID any more."""
        self._accounts.cancel(visit, user)

    @get(CALLBACK, Permission.PUBLIC, at_root=True, response_class=Response)
    def receive_answer(
        self,
        request: Request,
        state: Annotated[str, Query(max_length=500)] = "",
        code: Annotated[str, Query(max_length=500)] = "",
    ) -> Response:
        """ORCID sends users here. A cookie proves that the visit has begun in the same browser."""
        return self._accounts.receive(request, state, code)
