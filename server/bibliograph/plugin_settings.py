"""Settings of plugins for the whole installation, which administrators change in the client."""

from collections.abc import Callable, Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, JsonValue

from bibliograph.errors import InvalidRequest, NotFound
from bibliograph.settings_store import SettingsStore

MAX_LENGTH = 100_000


class SettingOption(BaseModel):
    """A value to choose."""

    value: str
    labels: dict[str, str]


class SettingField(BaseModel):
    """A setting. Texts are by language; there is always `en`."""

    id: str
    labels: dict[str, str]
    kind: Literal["text", "long", "number", "boolean", "choice", "secret"] = "text"
    """`secret` is only for `LibrarySettings`. Its value is encrypted, and the client never receives it"""
    default: str | int | bool = ""
    help: dict[str, str] = {}
    """What users should know to fill in the field"""
    minimum: int = 0
    """For numbers"""
    maximum: int | None = None
    """For numbers"""
    options: list[SettingOption] = []
    """For choices. `default` is the value of one of them"""
    only_if: dict[str, list[str]] = {}
    """Show the field only if other fields, which are choices, have one of these values"""


class PluginSettings:
    """The settings of a plugin. Return them from a method with `@provides(PluginSettings)`, and the client shows a form.

    Passwords and keys do not belong here, but into `context.secrets`. For settings of single libraries, see
    `LibrarySettings`.
    """

    def __init__(
        self,
        plugin_id: str,
        store: SettingsStore,
        fields: Sequence[SettingField],
        *,
        validate: Callable[[Mapping[str, JsonValue]], None] | None = None,
        changed: Callable[[], None] | None = None,
        check: Callable[[], str] | None = None,
    ):
        """
        Args:
            plugin_id: `context.plugin_id`
            store: `context.settings`
            fields: The settings in the order of the form
            validate: Raises `InvalidRequest` if the new values make no sense. It receives all values
            changed: Called after new values were stored
            check: Tries the settings that are stored, and returns a message for the administrator. The form has a
                button for it. It may block
        """
        if any(field.kind == "secret" for field in fields):
            raise ValueError("Passwords and keys for the whole installation belong into context.secrets")
        self.plugin_id = plugin_id
        self.fields = tuple(fields)
        self.check = check
        self._store = store
        self._validate = validate
        self._changed = changed

    def text(self, field_id: str) -> str:
        """The value of a text."""
        return str(self._value(field_id)).strip()

    def number(self, field_id: str) -> int:
        """The value of a number."""
        value = self._value(field_id)
        assert isinstance(value, int)
        return value

    def flag(self, field_id: str) -> bool:
        """The value of a boolean setting."""
        return self._value(field_id) is True

    def values(self) -> dict[str, JsonValue]:
        """All values."""
        return {field.id: self._value(field.id) for field in self.fields}

    def stored(self) -> list[str]:
        """The IDs of the settings that an administrator has changed. The others have their default."""
        return [field.id for field in self.fields if self._store.get(field.id) is not None]

    def change(self, values: Mapping[str, JsonValue]) -> None:
        """Store new values. Settings that are missing keep theirs, and None returns to the default.

        Raises:
            InvalidRequest: If a value is wrong. Then nothing is stored
        """
        effective: dict[str, JsonValue] = {}
        for field_id, value in values.items():
            field = field_of(self.fields, field_id)
            if value is not None and not fits(field, value):
                label = field.labels["en"]
                raise InvalidRequest(f"This is not a valid value for '{label}'{_range(field)}")
            effective[field_id] = field.default if value is None else value
        if self._validate:
            self._validate({**self.values(), **effective})
        for field_id, value in values.items():
            if value is None:
                self._store.delete(field_id)
            else:
                self._store.set(field_id, value)
        if self._changed:
            self._changed()

    def _value(self, field_id: str) -> JsonValue:
        field = field_of(self.fields, field_id)
        value = self._store.get(field_id, field.default)
        # An earlier version of the plugin may have stored something else
        return value if fits(field, value) else field.default


def field_of(fields: Sequence[SettingField], field_id: str) -> SettingField:
    """The field with an ID."""
    for field in fields:
        if field.id == field_id:
            return field
    raise NotFound(f"There is no setting '{field_id}'")


def _range(field: SettingField) -> str:
    """The end of a message about a wrong number."""
    if field.kind != "number":
        return ""
    if field.maximum is None:
        return f", which must be at least {field.minimum}"
    return f", which must be from {field.minimum} to {field.maximum}"


def fits(field: SettingField, value: JsonValue) -> bool:
    """Whether a value is possible for a field."""
    if field.kind == "choice":
        return value in [option.value for option in field.options]
    if field.kind == "boolean":
        return isinstance(value, bool)
    if field.kind == "number":
        if not isinstance(value, int) or isinstance(value, bool):
            return False
        return value >= field.minimum and (field.maximum is None or value <= field.maximum)
    return isinstance(value, str) and len(value) <= MAX_LENGTH
