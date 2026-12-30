"""Adds the GND to the authority files with which names can be linked."""

from collections.abc import Sequence

from bibliograph.plugin_api import (
    AuthoritySource,
    AuthoritySourceChanged,
    AuthoritySources,
    EntityKind,
    NamesChanged,
    PluginSettings,
    SettingField,
    SettingOption,
    on_start,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin

from .dnb import Dnb
from .entries import GND, Gnd
from .lobid import Lobid

LOBID = "lobid"


class Plugin(BasePlugin, AuthoritySources):
    """The server side of the plugin. It has no client side."""

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """Which service is asked."""
        self._settings = PluginSettings(
            self.context.plugin_id,
            self.context.settings,
            [
                SettingField(
                    id="service",
                    kind="choice",
                    default="dnb",
                    labels={"en": "Service", "de": "Dienst"},
                    help={
                        "en": "Both have the same entries. lobid sorts results by relevance and also finds professions, but its protection against bots can block this server. After saving, the button for checking tells whether the service answers.",
                        "de": "Beide haben dieselben Einträge. lobid sortiert Treffer nach Relevanz und findet auch Berufe, aber sein Schutz vor Bots kann diesen Server aussperren. Nach dem Speichern zeigt der Knopf zum Prüfen, ob der Dienst antwortet.",
                    },
                    options=[
                        SettingOption(
                            value="dnb",
                            labels={"en": "German National Library", "de": "Deutsche Nationalbibliothek"},
                        ),
                        SettingOption(value=LOBID, labels={"en": "lobid (hbz)", "de": "lobid (hbz)"}),
                    ],
                )
            ],
            changed=lambda: self.context.emit(AuthoritySourceChanged(prefix=GND)),
            check=self._check,
        )
        return self._settings

    def _check(self) -> str:
        """Search for somebody who is certainly there."""
        found = self._chosen().search(["goethe"], EntityKind.PERSON, 1)
        return f"The service for the GND answers, for example with {found[0].name}" if found else "Nothing was found"

    @provides(AuthoritySources)
    def sources(self) -> AuthoritySources:
        """The plugin `authorities` asks for them."""
        self._dnb = Dnb(self.context.web("GND", "https://services.dnb.de"))
        self._lobid = Lobid(self.context.web("GND", "https://lobid.org"))
        return self

    def authority_sources(self) -> Sequence[AuthoritySource]:
        """The service that an administrator has chosen."""
        return (self._chosen(),)

    def _chosen(self) -> Gnd:
        return self._lobid if self._settings.text("service") == LOBID else self._dnb

    @on_start
    def start(self) -> None:
        """Let all libraries ask for the names that they need."""
        self.context.emit(NamesChanged())
