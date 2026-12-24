"""Settings of plugins for the whole installation, which administrators change in the client."""

from collections.abc import Callable, Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, JsonValue

from bibliograph.errors import InvalidRequest, NotFound
from bibliograph.settings_store import SettingsStore

MAX_LENGTH = 100_000


class SettingField(BaseModel):
    """A setting. Texts are by language; there is always `en`."""

    id: str
    labels: dict[str, str]
    kind: Literal["text", "long", "number", "boolean"] = "text"
    default: str | int | bool = ""
    help: dict[str, str] = {}
    """What users should know to fill in the field"""
    minimum: int = 0
    """For numbers"""


class PluginSettings:
    """The settings of a plugin. Return them from a method with `@provides(PluginSettings)`, and the client shows a form.

    Passwords and keys do not belong here, but into `context.secrets`.
    """

    def __init__(
        self,
        plugin_id: str,
        store: SettingsStore,
        fields: Sequence[SettingField],
        *,
        validate: Callable[[Mapping[str, JsonValue]], None] | None = None,
        check: Callable[[], str] | None = None,
    ):
        """
        Args:
            plugin_id: `context.plugin_id`
            store: `context.settings`
            fields: The settings in the order of the form
            validate: Raises `InvalidRequest` if the new values make no sense. It receives all values
            check: Tries the settings that are stored, and returns a message for the administrator. The form has a
                button for it. It may block
        """
        self.plugin_id = plugin_id
        self.fields = tuple(fields)
        self.check = check
        self._store = store
        self._validate = validate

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

    def change(self, values: Mapping[str, JsonValue]) -> None:
        """Store new values. Settings that are missing keep theirs.

        Raises:
            InvalidRequest: If a value is wrong. Then nothing is stored
        """
        for field_id, value in values.items():
            field = self._field(field_id)
            if not _fits(field, value):
                label = field.labels["en"]
                raise InvalidRequest(f"This is not a valid value for '{label}'")
        if self._validate:
            self._validate({**self.values(), **values})
        for field_id, value in values.items():
            self._store.set(field_id, value)

    def _field(self, field_id: str) -> SettingField:
        for field in self.fields:
            if field.id == field_id:
                return field
        raise NotFound(f"There is no setting '{field_id}'")

    def _value(self, field_id: str) -> JsonValue:
        field = self._field(field_id)
        value = self._store.get(field_id, field.default)
        # An earlier version of the plugin may have stored something else
        return value if _fits(field, value) else field.default


def _fits(field: SettingField, value: JsonValue) -> bool:
    if field.kind == "boolean":
        return isinstance(value, bool)
    if field.kind == "number":
        return isinstance(value, int) and not isinstance(value, bool) and value >= field.minimum
    return isinstance(value, str) and len(value) <= MAX_LENGTH
