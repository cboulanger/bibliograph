"""Connects the catalogues of libraries that offer SRU and MARC 21."""

from collections.abc import Mapping, Sequence

from bibliograph.plugin_api import (
    EntryFunctions,
    InvalidRequest,
    ItemSource,
    ItemSources,
    PluginSettings,
    SettingField,
    entries_of,
    on_start,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import JsonValue

from .entries import ENTRIES, PLACES, Assistant, catalog_of, check, convert_text
from .sru import SruSource

CATALOGS = SettingField(
    id="catalogs",
    labels={"en": "Catalogues", "de": "Kataloge"},
    kind="list",
    help={
        "en": "Users can search in the catalogues with a tick.",
        "de": "Benutzer können in den Katalogen mit einem Häkchen suchen.",
    },
    entries=ENTRIES,
)


class Plugin(BasePlugin, ItemSources):
    """The server side of the plugin. It has no client side."""

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """The list of catalogues."""
        assistant = Assistant(self.context)
        self._settings = PluginSettings(
            self.context.plugin_id,
            self.context.settings,
            [CATALOGS],
            validate=_validate,
            entry_functions={CATALOGS.id: EntryFunctions(assistant.look_up, assistant.try_out)},
        )
        return self._settings

    @on_start
    def convert_settings(self) -> None:
        """Convert the lines of text that earlier versions have stored."""
        stored = self.context.settings.get(CATALOGS.id)
        if isinstance(stored, str):
            self.context.settings.set(CATALOGS.id, convert_text(stored))

    @provides(ItemSources)
    def item_sources(self) -> ItemSources:
        """The plugin `sources` asks for them."""
        return self

    def sources(self) -> Sequence[ItemSource]:
        """One for each catalogue that is switched on."""
        catalogs = {
            entry.id: catalog_of(entry.values) for entry in self._settings.entries(CATALOGS.id) if entry.enabled
        }
        return [
            SruSource(
                f"{self.context.plugin_id}-{entry_id}",
                catalog,
                self.context.web(catalog.name, catalog.address),
                PLACES.get(entry_id, SruSource.suggested_place),
            )
            for entry_id, catalog in catalogs.items()
        ]


def _validate(values: Mapping[str, JsonValue]) -> None:
    for entry in entries_of(CATALOGS, values[CATALOGS.id]):
        catalog = catalog_of(entry.values)
        problem = check(catalog)
        if problem:
            raise InvalidRequest(f"{catalog.name}: {problem[1]['en']}")
