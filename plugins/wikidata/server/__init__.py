"""Adds Wikidata to the authority files with which names can be linked, and to the services with citations."""

from collections.abc import Sequence

from bibliograph.plugin_api import (
    AuthoritySource,
    AuthoritySources,
    CitationSource,
    CitationSources,
    NamesChanged,
    PluginSettings,
    SettingField,
    SettingOption,
    on_start,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin

from .citations import WikidataCitations
from .source import LANGUAGES, Wikidata

ADDRESS = "https://www.wikidata.org/w/api.php"
GRAPHS = ("https://query-scholarly-next.wikidata.org", "https://query-next.wikidata.org")
"""The query service since November 2026: scholarly articles, and everything else"""


class Plugin(BasePlugin, AuthoritySources, CitationSources):
    """The server side of the plugin. It has no client side."""

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """The language of the names."""
        self._settings = PluginSettings(
            self.context.plugin_id,
            self.context.settings,
            [
                SettingField(
                    id="language",
                    kind="choice",
                    default="en",
                    labels={"en": "Language of names", "de": "Sprache der Namen"},
                    help={
                        "en": "Wikidata has names in many languages. If there is none in this language, another one is shown. A new choice applies to names that are fetched afterwards.",
                        "de": "Wikidata hat Namen in vielen Sprachen. Gibt es keinen in dieser Sprache, wird ein anderer gezeigt. Eine neue Auswahl gilt für Namen, die danach abgerufen werden.",
                    },
                    options=[
                        SettingOption(value=language, labels={"en": english, "de": german})
                        for language, (english, german) in LANGUAGES.items()
                    ],
                )
            ],
        )
        return self._settings

    @provides(AuthoritySources)
    def sources(self) -> AuthoritySources:
        """The plugin `authorities` asks for them."""
        self._wikidata = Wikidata(self.context.web("Wikidata", ADDRESS), lambda: self._settings.text("language"))
        return self

    def authority_sources(self) -> Sequence[AuthoritySource]:
        """Only one."""
        return (self._wikidata,)

    @provides(CitationSources)
    def citations(self) -> CitationSources:
        """The plugin `citation_data` asks for them, if it is there."""
        graphs = [self.context.web("Wikidata", address) for address in GRAPHS]
        self._citations = WikidataCitations(graphs, lambda: self._settings.text("language"))
        return self

    def citation_sources(self) -> Sequence[CitationSource]:
        """Only one."""
        return (self._citations,)

    @on_start
    def start(self) -> None:
        """Let all libraries ask for the names that they need."""
        self.context.emit(NamesChanged())
