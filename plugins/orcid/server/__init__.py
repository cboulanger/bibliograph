"""Adds ORCID to the authority files with which names can be linked."""

from collections.abc import Sequence

from bibliograph.plugin_api import AuthoritySource, AuthoritySources, NamesChanged, on_start, provides
from bibliograph.plugin_api import Plugin as BasePlugin

from .lookup import Orcid


class Plugin(BasePlugin, AuthoritySources):
    """The server side of the plugin. It has no client side."""

    @provides(AuthoritySources)
    def sources(self) -> AuthoritySources:
        """The plugin `authorities` asks for them."""
        self._orcid = Orcid(self.context.web("ORCID", "https://pub.orcid.org/v3.0"))
        return self

    def authority_sources(self) -> Sequence[AuthoritySource]:
        """The only one."""
        return (self._orcid,)

    @on_start
    def start(self) -> None:
        """Let all libraries ask for the names that they need."""
        self.context.emit(NamesChanged())
