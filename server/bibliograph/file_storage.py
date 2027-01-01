"""The settings that say where the files of attachments of a library are. The storages come from `zotero_storage`."""

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from pydantic import JsonValue
from zotero_storage import LocalStorage, S3Storage, Storage, StorageError, WebDavStorage
from zotero_storage import NotFound as NotInStorage

from bibliograph.errors import InvalidRequest, NotFound, ServiceUnavailable
from bibliograph.library_settings import LibraryValues
from bibliograph.plugin_settings import SettingField, SettingOption


class StorageKind(StrEnum):
    """Where files are kept."""

    LOCAL = "local"
    WEBDAV = "webdav"
    S3 = "s3"


_PLACES = {
    StorageKind.LOCAL: ("path",),
    StorageKind.WEBDAV: ("webdav_url", "webdav_user"),
    StorageKind.S3: ("s3_endpoint", "s3_bucket", "s3_prefix"),
}
"""The settings that decide which storage it is"""
_TEXTS = ("storage", "s3_region", "s3_key", *(name for names in _PLACES.values() for name in names))
_ADDRESSES = ("https://", "http://")


def storage_fields(
    only_if: Mapping[str, Sequence[str]] | None = None, webdav: Sequence[SettingField] = ()
) -> list[SettingField]:
    """The fields for `LibrarySettings` with which administrators choose a storage. `StorageSettings` reads them. Managers never
    see them.

    Args:
        only_if: When the plugin stores files at all, see `SettingField.only_if`
        webdav: Further fields that belong to a WebDAV server. They are shown only for this kind
    """
    always = {name: list(values) for name, values in (only_if or {}).items()}

    def only(kind: StorageKind) -> dict[str, list[str]]:
        return {**always, "storage": [kind.value]}

    fields = [
        SettingField(
            id="storage",
            kind="choice",
            default=StorageKind.LOCAL.value,
            labels={"en": "Storage for the files", "de": "Speicherort der Dateien"},
            options=[
                SettingOption(
                    value=StorageKind.LOCAL,
                    labels={"en": "Directory on the server", "de": "Verzeichnis auf dem Server"},
                ),
                SettingOption(value=StorageKind.WEBDAV, labels={"en": "WebDAV server", "de": "WebDAV-Server"}),
                SettingOption(value=StorageKind.S3, labels={"en": "S3 storage", "de": "S3-Speicher"}),
            ],
            only_if=always,
        ),
        SettingField(
            id="path",
            labels={"en": "Directory", "de": "Verzeichnis"},
            help={
                "en": "The complete path on the server. If it is empty, the files are in the data directory of Bibliograph.",
                "de": "Der vollständige Pfad auf dem Server. Wenn er leer ist, liegen die Dateien im Datenverzeichnis von Bibliograph.",
            },
            only_if=only(StorageKind.LOCAL),
        ),
        SettingField(
            id="webdav_url",
            labels={"en": "Address of the WebDAV server", "de": "Adresse des WebDAV-Servers"},
            only_if=only(StorageKind.WEBDAV),
        ),
        SettingField(
            id="webdav_user", labels={"en": "User name", "de": "Benutzername"}, only_if=only(StorageKind.WEBDAV)
        ),
        SettingField(
            id="webdav_password",
            kind="secret",
            labels={"en": "Password", "de": "Passwort"},
            only_if=only(StorageKind.WEBDAV),
        ),
        *(each.model_copy(update={"only_if": only(StorageKind.WEBDAV)}) for each in webdav),
        SettingField(id="s3_bucket", labels={"en": "Bucket", "de": "Bucket"}, only_if=only(StorageKind.S3)),
        SettingField(
            id="s3_prefix",
            labels={"en": "Beginning of the names", "de": "Anfang der Namen"},
            help={
                "en": "For example 'bibliograph/files', if the bucket contains other things too.",
                "de": "Zum Beispiel „bibliograph/files“, wenn der Bucket noch anderes enthält.",
            },
            only_if=only(StorageKind.S3),
        ),
        SettingField(
            id="s3_endpoint",
            labels={"en": "Address of the service", "de": "Adresse des Dienstes"},
            help={"en": "Empty for Amazon S3.", "de": "Leer für Amazon S3."},
            only_if=only(StorageKind.S3),
        ),
        SettingField(id="s3_region", labels={"en": "Region", "de": "Region"}, only_if=only(StorageKind.S3)),
        SettingField(id="s3_key", labels={"en": "Access key", "de": "Zugriffsschlüssel"}, only_if=only(StorageKind.S3)),
        SettingField(
            id="s3_secret",
            kind="secret",
            labels={"en": "Secret key", "de": "Geheimer Schlüssel"},
            only_if=only(StorageKind.S3),
        ),
    ]
    # Otherwise, a user could read and write everywhere on the server
    return [each.model_copy(update={"changed_by": "administrators"}) for each in fields]


@dataclass(frozen=True)
class StorageSettings:
    """What an administrator has entered in the fields of `storage_fields()`."""

    kind: StorageKind
    texts: Mapping[str, str]
    """All fields except the secrets"""
    webdav_password: str = field(repr=False)
    s3_secret: str = field(repr=False)

    @classmethod
    def read(cls, values: LibraryValues, changes: Mapping[str, JsonValue] | None = None) -> "StorageSettings":
        """Read the settings of a library.

        Args:
            values: The present ones
            changes: Those that shall replace them, as `LibrarySettings` passes them to `validate`
        """
        changes = changes or {}

        def secret(name: str) -> str:
            return str(changes[name] or "") if name in changes else values.secret(name)

        present = {**values.values(), **changes}
        texts = {name: str(present[name] or "").strip() for name in _TEXTS}
        return cls(StorageKind(texts["storage"]), texts, secret("webdav_password"), secret("s3_secret"))

    def check(self) -> None:
        """Refuse settings that cannot work.

        Raises:
            InvalidRequest: With a message for the administrator
        """
        if self.kind is StorageKind.WEBDAV:
            if not self.texts["webdav_url"].startswith(_ADDRESSES):
                raise InvalidRequest("The address of the WebDAV server starts with https://")
        elif self.kind is StorageKind.S3:
            if not self.texts["s3_bucket"]:
                raise InvalidRequest("The name of the bucket is missing")
            if self.texts["s3_endpoint"] and not self.texts["s3_endpoint"].startswith(_ADDRESSES):
                raise InvalidRequest("The address of the S3 service starts with https://")
        elif self.texts["path"] and not Path(self.texts["path"]).is_absolute():
            raise InvalidRequest(
                "The path of the directory has to be complete, starting at the root of the file system"
            )

    @property
    def place(self) -> tuple[str, ...]:
        """Describes the storage, without passwords. If it changes, the files are somewhere else."""
        return (self.kind, *(self.texts[name] for name in _PLACES[self.kind]))

    def open(self, name: str, default: Path, webdav_directory: str = "") -> Storage:
        """The storage for the files of one library.

        Args:
            name: For the directory of the library in a place that others may use too
            default: Local directory of the library if the administrator has given none
            webdav_directory: Name of the directory on a WebDAV server. Empty: one that no Zotero app uses
        """
        if self.kind is StorageKind.WEBDAV:
            return WebDavStorage(
                self.texts["webdav_url"],
                self.texts["webdav_user"],
                self.webdav_password,
                webdav_directory or f"bibliograph-{name}",
            )
        if self.kind is StorageKind.S3:
            return S3Storage(
                self.texts["s3_bucket"],
                "/".join(part for part in (self.texts["s3_prefix"].strip("/"), name) if part),
                access_key=self.texts["s3_key"],
                secret_key=self.s3_secret,
                endpoint=self.texts["s3_endpoint"],
                region=self.texts["s3_region"],
            )
        return LocalStorage(Path(self.texts["path"]) / name if self.texts["path"] else default)


@contextmanager
def storage_errors() -> Iterator[None]:
    """Raise errors of Bibliograph instead of those of a storage. Both have messages for users."""
    try:
        yield
    except NotInStorage as error:
        raise NotFound(str(error)) from error
    except StorageError as error:
        raise ServiceUnavailable(str(error)) from error
