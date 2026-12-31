"""Settings that plugins have for single libraries, for example the address of a library that belongs to another system.

Administrators change them in the client, in the list of libraries. A plugin can allow it to the managers of a library too.
"""

import json
from collections.abc import Callable, Collection, Mapping, Sequence

from pydantic import JsonValue

from bibliograph.database import Database
from bibliograph.errors import InvalidRequest
from bibliograph.plugin_settings import SettingField, field_of, fits
from bibliograph.secret_store import SecretStore


class LibrarySettingsStore:
    """The values of one plugin. They are deleted together with the library."""

    def __init__(self, database: Database, secrets: SecretStore, plugin_id: str):
        self._database = database
        self._secrets = secrets
        self._plugin_id = plugin_id

    def all(self, library_id: str) -> dict[str, JsonValue]:
        """Everything that is stored for a library, without the secrets."""
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT name, value FROM library_settings WHERE library_id = ? AND plugin = ?",
                (library_id, self._plugin_id),
            ).fetchall()
        return {row["name"]: json.loads(row["value"]) for row in rows}

    def get(self, library_id: str, name: str, default: JsonValue = None) -> JsonValue:
        """One value, or the default if it was never set."""
        return self.all(library_id).get(name, default)

    def libraries_with(self, name: str, value: JsonValue) -> set[str]:
        """The IDs of the libraries for which a value was stored. Those that have it as default are not among them."""
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT library_id FROM library_settings WHERE plugin = ? AND name = ? AND value = ?",
                (self._plugin_id, name, json.dumps(value)),
            ).fetchall()
        return {row["library_id"] for row in rows}

    def set(self, library_id: str, values: Mapping[str, JsonValue]) -> None:
        """Store some values. None removes one, so that the default applies again. The library has to exist."""
        with self._database.write() as connection:
            connection.executemany(
                "INSERT OR REPLACE INTO library_settings (library_id, plugin, name, value) VALUES (?, ?, ?, ?)",
                [
                    (library_id, self._plugin_id, name, json.dumps(value))
                    for name, value in values.items()
                    if value is not None
                ],
            )
            connection.executemany(
                "DELETE FROM library_settings WHERE library_id = ? AND plugin = ? AND name = ?",
                [(library_id, self._plugin_id, name) for name, value in values.items() if value is None],
            )

    def secret(self, library_id: str, name: str) -> str | None:
        """A key or password, or None if there is none. It is encrypted in the file."""
        return self._secrets.get_for_library(self._service(name), library_id)

    def has_secret(self, library_id: str, name: str) -> bool:
        """Whether a key or password is stored."""
        return self._secrets.has_for_library(self._service(name), library_id)

    def set_secret(self, library_id: str, name: str, value: str | None) -> None:
        """Store a key or password. None deletes it."""
        self._secrets.set_for_library(self._service(name), library_id, value)

    def _service(self, name: str) -> str:
        return f"{self._plugin_id}.{name}"


class LibraryValues:
    """The settings of one library, to read."""

    def __init__(self, library_id: str, fields: Sequence[SettingField], store: LibrarySettingsStore):
        self.library_id = library_id
        self._fields = fields
        self._store = store
        self._stored = store.all(library_id)

    def text(self, field_id: str) -> str:
        """The value of a text or a choice."""
        return str(self._value(field_of(self._fields, field_id))).strip()

    def number(self, field_id: str) -> int:
        """The value of a number."""
        value = self._value(field_of(self._fields, field_id))
        assert isinstance(value, int)
        return value

    def flag(self, field_id: str) -> bool:
        """The value of a boolean setting."""
        return self._value(field_of(self._fields, field_id)) is True

    def secret(self, field_id: str) -> str:
        """A key or password, or an empty text if there is none."""
        return self._store.secret(self.library_id, field_id) or ""

    def values(self) -> dict[str, JsonValue]:
        """All values except secrets."""
        return {field.id: self._value(field) for field in self._fields if field.kind != "secret"}

    def stored(self) -> list[str]:
        """The IDs of the settings that an administrator has changed, without secrets. The others have their default."""
        return [field.id for field in self._fields if field.kind != "secret" and field.id in self._stored]

    def stored_secrets(self) -> list[str]:
        """The IDs of the secrets that are there."""
        return [
            field.id
            for field in self._fields
            if field.kind == "secret" and self._store.has_secret(self.library_id, field.id)
        ]

    def _value(self, field: SettingField) -> JsonValue:
        value = self._stored.get(field.id, field.default)
        return value if fits(field, value) else field.default


class LibrarySettings:
    """The settings that a plugin has for libraries. Return them from a method with `@provides(LibrarySettings)`.

    The client shows them below each library that they apply to, see `PluginSettings` for those of the installation.
    """

    def __init__(
        self,
        plugin_id: str,
        store: LibrarySettingsStore,
        fields: Sequence[SettingField],
        *,
        kinds: Collection[str] | None = None,
        for_managers: bool = False,
        validate: Callable[[LibraryValues, Mapping[str, JsonValue]], None] | None = None,
        changed: Callable[[str], None] | None = None,
        check: Callable[[str], str] | None = None,
    ):
        """
        Args:
            plugin_id: `context.plugin_id`
            store: `context.library_settings`
            fields: The settings in the order of the form
            kinds: The kinds of libraries that have these settings. None: all
            for_managers: Whether the managers of a library can change the settings too, not only administrators. For single
                fields, `SettingField.changed_by` can be stricter
            validate: Receives the present values and those that shall change, with the default for a setting that returns
                to it. Raises `InvalidRequest` if they make no
                sense
            changed: Called with the ID of a library after its settings were changed
            check: Tries the stored settings of a library, and returns a message for the administrator. The form has a
                button for it. It may block
        """
        if any(field.kind == "list" for field in fields):
            raise ValueError("Lists are only for the settings of the installation")
        self.plugin_id = plugin_id
        self.fields = tuple(fields)
        self.kinds = None if kinds is None else frozenset(kinds)
        self.for_managers = for_managers
        self.check = check
        self._store = store
        self._validate = validate
        self._changed = changed

    def fields_for(self, *, is_admin: bool, is_owner: bool, has_owner: bool) -> tuple[SettingField, ...]:
        """The settings that a user can see and change, who manages the library or is an administrator.

        Args:
            is_admin: Whether the user is an administrator
            is_owner: Whether the library belongs to the user
            has_owner: Whether it belongs to anybody
        """
        if not (is_admin or self.for_managers):
            return ()
        allowed = {
            "managers": True,
            "owner": is_owner or (is_admin and not has_owner),
            "administrators": is_admin,
        }
        return tuple(field for field in self.fields if allowed[field.changed_by])

    def of(self, library_id: str) -> LibraryValues:
        """The settings of a library as they are now."""
        return LibraryValues(library_id, self.fields, self._store)

    def change(self, library_id: str, values: Mapping[str, JsonValue]) -> None:
        """Store new values. Settings that are missing keep theirs, and None returns to the default. For secrets, it deletes the
        present one.

        Raises:
            InvalidRequest: If a value is wrong. Then nothing is stored
        """
        secrets: dict[str, str | None] = {}
        others: dict[str, JsonValue] = {}
        effective: dict[str, JsonValue] = {}
        for field_id, value in values.items():
            field = field_of(self.fields, field_id)
            if field.kind == "secret" and (value is None or isinstance(value, str) and value.strip()):
                secrets[field_id] = value
            elif field.kind != "secret" and value is None:
                others[field_id] = None
                effective[field_id] = field.default
            elif field.kind != "secret" and fits(field, value):
                others[field_id] = effective[field_id] = value.strip() if isinstance(value, str) else value
            else:
                raise InvalidRequest(f"This is not a valid value for '{field.labels['en']}'")
        if self._validate:
            self._validate(self.of(library_id), {**effective, **secrets})
        self._store.set(library_id, others)
        for field_id, secret in secrets.items():
            self._store.set_secret(library_id, field_id, secret)
        if self._changed:
            self._changed(library_id)
