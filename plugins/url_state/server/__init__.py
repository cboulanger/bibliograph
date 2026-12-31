"""Which parts of what the user sees appear in the address of the page. The client writes and reads the address."""

from collections.abc import Sequence

from bibliograph.plugin_api import (
    Access,
    AddressPart,
    AddressParts,
    ClientEvent,
    EntryField,
    EntryFunctions,
    EntryList,
    Permission,
    PluginSettings,
    SettingEntry,
    SettingField,
    User,
    get,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel

PARTS = SettingField(
    id="parts",
    labels={"en": "Parts of the address", "de": "Teile der Adresse"},
    kind="list",
    help={
        "en": "What the address of the page tells. A part without a tick is neither written nor followed in links. Without the library, nothing in it can be in the address either.",
        "de": "Was die Adresse der Seite angibt. Ein Teil ohne Haken wird weder geschrieben noch in Links beachtet. Ohne die Bibliothek kann auch nichts aus ihr in der Adresse stehen.",
    },
    entries=EntryList(fields=[EntryField(id="name", labels={"en": "Name"}, required=True)]),
)


class PartsChanged(ClientEvent, name="url_state.changed"):
    """An administrator has chosen other parts."""

    def visible_to(self, user: User, access: Access) -> bool:
        return True


class PartState(BaseModel):
    """What the client has to know about a part."""

    id: str
    needs: list[str]
    enabled: bool
    """Whether it is switched on, and those that it needs too"""


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @provides(AddressParts)
    def address_parts(self) -> AddressParts:
        """The library belongs to the core, so nobody else describes it."""
        return AddressParts([AddressPart(id="library", labels={"en": "Library", "de": "Bibliothek"})])

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """The choice of the parts."""
        self._settings = PluginSettings(
            self.context.plugin_id,
            self.context.settings,
            [PARTS],
            changed=lambda: self.context.emit(PartsChanged()),
            entry_functions={PARTS.id: EntryFunctions(known=self._entries)},
        )
        return self._settings

    @get("/parts", Permission.VISIT)
    def list_parts(self) -> list[PartState]:
        """All parts that the active plugins know."""
        ticked = {entry.id for entry in self._settings.entries(PARTS.id) if entry.enabled}
        parts = self._parts()

        def is_enabled(part_id: str, above: frozenset[str] = frozenset()) -> bool:
            # Parts that need each other can never be complete
            return (
                part_id in ticked
                and part_id in parts
                and part_id not in above
                and all(is_enabled(needed, above | {part_id}) for needed in parts[part_id].needs)
            )

        return [PartState(id=part.id, needs=part.needs, enabled=is_enabled(part.id)) for part in parts.values()]

    def _parts(self) -> dict[str, AddressPart]:
        parts: dict[str, AddressPart] = {}
        for plugin_id, provided in self.context.providers(AddressParts):
            for part in provided.parts:
                if part.id in parts:
                    self.context.logger.error(
                        "The part '%s' of the plugin '%s' has an ID that is taken", part.id, plugin_id
                    )
                else:
                    parts[part.id] = part
        return parts

    def _entries(self) -> Sequence[SettingEntry]:
        return [
            SettingEntry(id=part.id, values={"name": part.labels["en"]}, labels=part.labels)
            for part in self._parts().values()
        ]
