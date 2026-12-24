"""Connects the catalogues of libraries that offer SRU and MARC 21."""

from collections.abc import Mapping, Sequence

from bibliograph.plugin_api import (
    InvalidRequest,
    ItemSource,
    ItemSources,
    PluginSettings,
    SettingField,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import JsonValue

from .sru import Catalog, SruSource

DEFAULT = """K10plus | https://sru.k10plus.de/opac-de-627 | marcxml | pica.all="{word}" | pica.isb="{isbn}" | https://opac.k10plus.de/DB=2.299/PPNSET?PPN={id}
Deutsche Nationalbibliothek | https://services.dnb.de/sru/dnb | MARC21-xml | WOE="{word}" | NUM="{isbn}" | https://d-nb.info/{id}"""


class Plugin(BasePlugin, ItemSources):
    """The server side of the plugin. It has no client side."""

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """The list of catalogues."""
        self._settings = PluginSettings(
            self.context.plugin_id,
            self.context.settings,
            [
                SettingField(
                    id="catalogs",
                    labels={"en": "Catalogues", "de": "Kataloge"},
                    kind="long",
                    default=DEFAULT,
                    help={
                        "en": "One line for each: name | address of the SRU server | record schema with MARC 21 | condition for each word, with {word} | condition for an ISBN, with {isbn} | page about a title, with {id}. The last two may be missing.",
                        "de": "Eine Zeile pro Katalog: Name | Adresse des SRU-Servers | Datensatzformat mit MARC 21 | Bedingung für jedes Wort, mit {word} | Bedingung für eine ISBN, mit {isbn} | Seite über einen Titel, mit {id}. Die letzten beiden dürfen fehlen.",
                    },
                )
            ],
            validate=_validate,
        )
        return self._settings

    @provides(ItemSources)
    def item_sources(self) -> ItemSources:
        """The plugin `sources` asks for them."""
        return self

    def sources(self) -> Sequence[ItemSource]:
        """One for each catalogue."""
        return [
            SruSource(f"{self.context.plugin_id}-{number}", catalog, self.context.web(catalog.name, catalog.address))
            for number, catalog in enumerate(read_catalogs(self._settings.text("catalogs")))
        ]


def read_catalogs(text: str) -> list[Catalog]:
    """The catalogues in the setting.

    Raises:
        InvalidRequest: If a line is not complete
    """
    catalogs = []
    for line in filter(str.strip, text.splitlines()):
        parts = [part.strip() for part in line.split("|")]
        name, address, schema, words, isbn, page = (*parts, "", "", "", "", "", "")[:6]
        if not (name and schema and "{word}" in words and address.startswith(("https://", "http://"))):
            raise InvalidRequest(f"This line is not complete: {line.strip()}")
        catalogs.append(Catalog(name, address, schema, words, isbn, page))
    return catalogs


def _validate(values: Mapping[str, JsonValue]) -> None:
    read_catalogs(str(values["catalogs"]))
