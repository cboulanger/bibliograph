"""Settings of plugins for the whole installation, which administrators change in the client."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError, model_validator

from bibliograph.errors import InvalidRequest, NotFound
from bibliograph.settings_store import SettingsStore

MAX_LENGTH = 100_000
MAX_ENTRIES = 1000
MAX_ENTRY_LENGTH = 2000
"""For a text in an entry"""
ID_LETTERS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789-")


class SettingOption(BaseModel):
    """A value to choose."""

    value: str
    labels: dict[str, str]


class EntryField(BaseModel):
    """A text in the entries of a list. Texts for users are by language; there is always `en`."""

    id: str
    labels: dict[str, str]
    help: dict[str, str] = {}
    example: dict[str, str] = {}
    """Shown in the empty field"""
    required: bool = False
    choice_labels: dict[str, str] = {}
    """The label while the user can choose from the values that a look-up has found. Empty: `labels`"""


class SettingEntry(BaseModel):
    """An entry of a list."""

    id: str
    """Lower-case letters, digits and hyphens"""
    values: dict[str, str]
    """By the ID of the field"""
    labels: dict[str, str] = {}
    """The name by language, for an entry that the plugin brings along and that is no proper name. Empty: that in `values`"""
    enabled: bool = True


class EntryList(BaseModel):
    """What the entries of a setting of the kind `list` consist of."""

    fields: list[EntryField]
    """In the order of the dialog. One of them is the name of the entry"""
    name: str = "name"
    """ID of the field with the name"""
    address: str = ""
    """ID of a field with an address on the web, whose server is shown below the name. A look-up begins with it"""
    add: dict[str, str] = {}
    """Title of the dialog and label of the button for a new entry, such as "Add a catalogue". Empty if administrators
    cannot add entries"""
    edit: dict[str, str] = {}
    """Title of the dialog for an entry that exists"""
    known: list[SettingEntry] = []
    """Entries that the plugin brings along. Administrators can only switch them on and off, and sort them"""
    can_switch: bool = True
    """Whether entries can be switched on and off"""
    can_sort: bool = False
    """Whether administrators decide about the order. Otherwise the client sorts the entries by name"""
    can_look_up: bool = False
    """Whether there is an `EntryFunctions.look_up`"""
    trial: dict[str, str] = {}
    """Label of the text for a trial, such as "Try a search". Empty if there is no `EntryFunctions.try_out`"""


class EntryOption(BaseModel):
    """A possible value of a field."""

    value: str
    label: str
    note: str = ""
    """Something technical, shown behind the label"""


class LookUp(BaseModel):
    """What a plugin has found out about an entry."""

    message: dict[str, str]
    is_complete: bool = True
    """Whether the message is good news. Otherwise the user has to fill in fields"""
    is_usable: bool = True
    """False if the entry cannot be added"""
    values: dict[str, str] = {}
    """Values for the fields"""
    options: dict[str, list[EntryOption]] = {}
    """Values to choose from, the likely ones first"""


class TrialResult(BaseModel):
    """Something that was found in a trial."""

    title: str
    note: str = ""


class Trial(BaseModel):
    """The result of trying an entry."""

    total: int = 0
    results: list[TrialResult] = []
    """The first few"""
    placeholders: dict[str, dict[str, str]] = {}
    """By the ID of a field: texts that the client replaces there. So the user can enter an example, such as the address of
    a page about one of the results"""
    problem: dict[str, str] = {}
    """What went wrong"""
    field: str = ""
    """ID of the field with the problem, if it is known"""


@dataclass(frozen=True)
class EntryFunctions:
    """How a plugin helps with an entry that is not stored yet. The functions may block."""

    look_up: Callable[[Mapping[str, str]], LookUp] | None = None
    """Completes an entry, of which at least the address is there"""
    try_out: Callable[[Mapping[str, str], str], Trial] | None = None
    """Tries an entry with a text from the user"""
    known: Callable[[], Sequence[SettingEntry]] | None = None
    """Further entries that the plugin brings along, if they are known only while it runs, for example because a server names
    them. It is called often, so it must not block. An entry of the administrators with the same ID comes first"""


class ListValue(BaseModel):
    """What is stored for a list. Entries that the plugin brings along follow its present version."""

    model_config = ConfigDict(extra="forbid", strict=True)

    own: list[SettingEntry] = []
    """Entries of the administrators"""
    enabled: dict[str, bool] = {}
    """By the ID of any entry: whether it was switched on or off"""
    order: list[str] = []
    """The IDs of the entries, if an administrator has sorted them. It can name entries that are not there at present"""


class SettingField(BaseModel):
    """A setting. Texts are by language; there is always `en`."""

    id: str
    labels: dict[str, str]
    kind: Literal["text", "long", "number", "boolean", "choice", "secret", "list"] = "text"
    """`secret` is only for `LibrarySettings`. Its value is encrypted, and the client never receives it. `list` is only for
    `PluginSettings`"""
    default: str | int | bool | dict[str, JsonValue] = ""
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
    entries: EntryList | None = None
    """For lists"""
    changed_by: Literal["managers", "owner", "administrators"] = "managers"
    """Only for `LibrarySettings` with `for_managers`: who can see and change the field. `owner` is for what concerns the
    accounts of the owner, so administrators can change it only if the library has no owner. `administrators` is for what
    concerns the server, such as directories"""

    @model_validator(mode="after")
    def _check_list(self) -> Self:
        if (self.kind == "list") != (self.entries is not None):
            raise ValueError("A list needs `entries`, and nothing else has them")
        if self.kind == "list":
            self.default = {"own": [], "enabled": {}, "order": []}
        return self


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
        entry_functions: Mapping[str, EntryFunctions] | None = None,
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
            entry_functions: By the ID of a list: how the plugin helps with its entries
        """
        if any(field.kind == "secret" for field in fields):
            raise ValueError("Passwords and keys for the whole installation belong into context.secrets")
        self.entry_functions = dict(entry_functions or {})
        for field in fields:
            functions = self.entry_functions.get(field.id, EntryFunctions())
            if field.entries and field.entries.can_look_up != (functions.look_up is not None):
                raise ValueError("`can_look_up` and `look_up` belong together")
            if field.entries and bool(field.entries.trial) != (functions.try_out is not None):
                raise ValueError("`trial` and `try_out` belong together")
        self.plugin_id = plugin_id
        self._fields = tuple(fields)
        self.check = check
        self._store = store
        self._validate = validate
        self._changed = changed

    @property
    def fields(self) -> tuple[SettingField, ...]:
        """The settings, with the entries that are known at present."""
        return tuple(self._with_known(field) for field in self._fields)

    def _with_known(self, field: SettingField) -> SettingField:
        find = self.entry_functions.get(field.id, EntryFunctions()).known
        if find is None or field.entries is None:
            return field
        try:
            own = {entry.id for entry in ListValue.model_validate(self._store.get(field.id, {})).own}
        except ValidationError:
            own = set()
        known = [*field.entries.known, *(entry for entry in find() if entry.id not in own)]
        return field.model_copy(update={"entries": field.entries.model_copy(update={"known": known})})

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

    def entries(self, field_id: str) -> list[SettingEntry]:
        """The entries of a list, also those that are switched off, see `entries_of`."""
        return entries_of(field_of(self.fields, field_id), self._value(field_id))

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


def entries_of(field: SettingField, value: JsonValue) -> list[SettingEntry]:
    """The entries that belong to the value of a list, for example in `validate`.

    They have the order of the administrators. Entries that it does not name follow: first those of the plugin, then those
    of the administrators.
    """
    assert field.entries
    stored = ListValue.model_validate(value)
    places = {entry_id: place for place, entry_id in enumerate(stored.order)}
    return [
        entry.model_copy(update={"enabled": stored.enabled.get(entry.id, entry.enabled)})
        for entry in sorted([*field.entries.known, *stored.own], key=lambda entry: places.get(entry.id, len(places)))
    ]


def _fits_list(entries: EntryList, value: JsonValue) -> bool:
    try:
        stored = ListValue.model_validate(value)
    except ValidationError:
        return False
    own, order = stored.own, stored.order
    if (own and not entries.add) or (order and not entries.can_sort) or (stored.enabled and not entries.can_switch):
        return False
    ids = [entry.id for entry in [*entries.known, *own]]
    fields = {field.id: field.required for field in entries.fields}
    return (
        len(own) <= MAX_ENTRIES
        and len(order) <= MAX_ENTRIES
        and len(set(order)) == len(order)
        and len(set(ids)) == len(ids)
        and all(_is_id(entry.id) and _is_complete(entry, fields) for entry in own)
    )


def _is_id(text: str) -> bool:
    return 0 < len(text) <= 64 and all(letter in ID_LETTERS for letter in text)


def _is_complete(entry: SettingEntry, fields: Mapping[str, bool]) -> bool:
    """Whether the entry has all fields that are required, and no unknown ones."""
    return all(name in fields and len(text) <= MAX_ENTRY_LENGTH for name, text in entry.values.items()) and all(
        entry.values.get(name, "").strip() for name, is_required in fields.items() if is_required
    )


def _range(field: SettingField) -> str:
    """The end of a message about a wrong number."""
    if field.kind != "number":
        return ""
    if field.maximum is None:
        return f", which must be at least {field.minimum}"
    return f", which must be from {field.minimum} to {field.maximum}"


def fits(field: SettingField, value: JsonValue) -> bool:
    """Whether a value is possible for a field."""
    if field.entries:
        return _fits_list(field.entries, value)
    if field.kind == "choice":
        return value in [option.value for option in field.options]
    if field.kind == "boolean":
        return isinstance(value, bool)
    if field.kind == "number":
        if not isinstance(value, int) or isinstance(value, bool):
            return False
        return value >= field.minimum and (field.maximum is None or value <= field.maximum)
    return isinstance(value, str) and len(value) <= MAX_LENGTH
