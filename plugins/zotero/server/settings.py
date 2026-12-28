"""What administrators set for each library."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from bibliograph.plugin_api import (
    InvalidRequest,
    LibraryUnavailable,
    LibraryValues,
    SettingField,
    SettingOption,
    StorageKind,
    StorageSettings,
    storage_fields,
)
from pydantic import JsonValue
from zotero_replica import ENDPOINT, LibraryId, Storage

KIND = "zotero"
ENDPOINT_FIELD = "endpoint"


class Mode(StrEnum):
    """How a library is used."""

    COPY = "copy"
    """There is a local copy, which is synchronized"""
    DIRECT = "direct"
    """Everything is passed on to Zotero"""


class FileMode(StrEnum):
    """What happens with the files of attachments in the local copy."""

    ALWAYS = "always"
    ON_DEMAND = "on_demand"
    NONE = "none"


def _options(**labels: tuple[str, str]) -> list[SettingOption]:
    return [SettingOption(value=value, labels={"en": en, "de": de}) for value, (en, de) in labels.items()]


_WITH_COPY = {"mode": [Mode.COPY.value]}
_WITH_FILES = {**_WITH_COPY, "files": [FileMode.ALWAYS.value, FileMode.ON_DEMAND.value]}
LIBRARY_FIELDS = [
    SettingField(
        id="address",
        labels={"en": "Library in Zotero", "de": "Bibliothek in Zotero"},
        help={
            "en": "The address of a group on zotero.org, or 'groups/<number>', or 'users/<number>' for the library of a user. The number of a user is on the page where Zotero creates keys.",
            "de": "Die Adresse einer Gruppe auf zotero.org, oder „groups/<Nummer>“, oder „users/<Nummer>“ für die Bibliothek eines Benutzers. Die Nummer eines Benutzers steht auf der Seite, auf der Zotero Schlüssel erstellt.",
        },
    ),
    SettingField(
        id="api_key",
        kind="secret",
        labels={"en": "Key for Zotero", "de": "Schlüssel für Zotero"},
        help={
            "en": "Create it on https://www.zotero.org/settings/keys. Everybody who may use this library uses it with this key, and Zotero shows the owner of the key as the author of all changes. Public libraries can be read without a key.",
            "de": "Erstellen Sie ihn auf https://www.zotero.org/settings/keys. Alle, die diese Bibliothek nutzen dürfen, nutzen sie mit diesem Schlüssel, und Zotero zeigt den Besitzer des Schlüssels als Urheber aller Änderungen. Öffentliche Bibliotheken können ohne Schlüssel gelesen werden.",
        },
    ),
    SettingField(
        id="mode",
        kind="choice",
        default=Mode.COPY.value,
        labels={"en": "Use", "de": "Nutzung"},
        options=_options(
            copy=("With a local copy that is synchronized", "Mit einer lokalen Kopie, die synchronisiert wird"),
            direct=("Directly in Zotero", "Direkt in Zotero"),
        ),
        help={
            "en": "A copy is fast, can be searched in all ways, and works without a connection to Zotero. Without a copy, every step waits for Zotero, only simple searches are possible, and names cannot have identifiers.",
            "de": "Eine Kopie ist schnell, kann auf alle Arten durchsucht werden und funktioniert ohne Verbindung zu Zotero. Ohne Kopie wartet jeder Schritt auf Zotero, nur einfache Suchen sind möglich, und Namen können keine Kennungen haben.",
        },
    ),
    SettingField(
        id="minutes",
        kind="number",
        default=15,
        labels={"en": "Minutes between two synchronizations", "de": "Minuten zwischen zwei Synchronisierungen"},
        help={
            "en": "In addition, the library is synchronized when somebody opens or changes it. 0 switches the regular synchronization off.",
            "de": "Außerdem wird die Bibliothek synchronisiert, wenn jemand sie öffnet oder ändert. 0 schaltet die regelmäßige Synchronisierung aus.",
        },
        only_if=_WITH_COPY,
    ),
    SettingField(
        id="files",
        kind="choice",
        default=FileMode.ALWAYS.value,
        labels={"en": "Attached files", "de": "Angehängte Dateien"},
        options=_options(
            always=("Copy all files", "Alle Dateien kopieren"),
            on_demand=("Copy a file when somebody opens it", "Eine Datei kopieren, wenn jemand sie öffnet"),
            none=("Leave them in Zotero", "In Zotero lassen"),
        ),
        only_if=_WITH_COPY,
    ),
    *storage_fields(
        _WITH_FILES,
        webdav=[
            SettingField(
                id="webdav_shared",
                kind="boolean",
                default=False,
                labels={"en": "Shared with Zotero apps", "de": "Gemeinsam mit Zotero-Programmen"},
                help={
                    "en": "Switch this on if your Zotero apps synchronize the files of this library with the same address, instead of Zotero's own storage. Zotero allows this only for the libraries of users.",
                    "de": "Schalten Sie das ein, wenn Ihre Zotero-Programme die Dateien dieser Bibliothek über dieselbe Adresse synchronisieren statt über den Speicher von Zotero. Zotero erlaubt das nur für Bibliotheken von Benutzern.",
                },
            ),
        ],
    ),
]

PLUGIN_FIELDS = [
    SettingField(
        id=ENDPOINT_FIELD,
        default=ENDPOINT,
        labels={"en": "Address of Zotero's web API", "de": "Adresse der Web-API von Zotero"},
        help={
            "en": "Change it only if you run a Zotero server of your own.",
            "de": "Ändern Sie sie nur, wenn Sie einen eigenen Zotero-Server betreiben.",
        },
    )
]


@dataclass(frozen=True)
class LibraryConfig:
    """The settings of a library, checked."""

    library_id: str
    address: LibraryId
    api_key: str
    mode: Mode
    minutes: int
    files: FileMode
    storage: StorageSettings
    values: LibraryValues

    @classmethod
    def read(cls, values: LibraryValues) -> "LibraryConfig":
        """Read the settings.

        Raises:
            LibraryUnavailable: If an administrator has not filled in the form yet
        """
        try:
            address = LibraryId.parse(values.text("address"))
        except ValueError as error:
            raise LibraryUnavailable(
                "An administrator has to enter first which library in Zotero this is: menu Admin, Libraries"
            ) from error
        return cls(
            library_id=values.library_id,
            address=address,
            api_key=values.secret("api_key"),
            mode=Mode(values.text("mode")),
            minutes=values.number("minutes"),
            files=FileMode(values.text("files")),
            storage=StorageSettings.read(values),
            values=values,
        )

    @property
    def shares_files(self) -> bool:
        """Whether Zotero apps use the same storage."""
        return self.storage.kind is StorageKind.WEBDAV and self.values.flag("webdav_shared")

    @property
    def storage_place(self) -> str:
        """Describes where the files are, without passwords. If it changes, the files are somewhere else."""
        kind, *rest = self.storage.place
        return " ".join([kind, str(self.shares_files), *rest])

    def open_storage(self, default: Path) -> Storage:
        """The storage for files.

        Args:
            default: Directory to use if none is given
        """
        return self.storage.open(self.library_id, default, webdav_directory="zotero" if self.shares_files else "")


def check_values(present: LibraryValues, changes: Mapping[str, JsonValue]) -> None:
    """Refuse settings that make no sense together."""
    values = {**present.values(), **changes}

    def text(name: str) -> str:
        return str(values.get(name) or "").strip()

    try:
        address = LibraryId.parse(text("address"))
    except ValueError as error:
        raise InvalidRequest(str(error)) from error
    if text("mode") != Mode.COPY or text("files") == FileMode.NONE:
        return
    storage = StorageSettings.read(present, changes)
    storage.check()
    if storage.kind is StorageKind.WEBDAV and values.get("webdav_shared") and address.kind != "user":
        raise InvalidRequest("Zotero apps keep the files of groups only in Zotero's own storage")
