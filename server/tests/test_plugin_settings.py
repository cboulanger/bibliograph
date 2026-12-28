from collections.abc import Mapping
from pathlib import Path

import pytest
from bibliograph.database import Database
from bibliograph.errors import InvalidRequest, NotFound
from bibliograph.plugin_settings import (
    EntryField,
    EntryFunctions,
    EntryList,
    LookUp,
    PluginSettings,
    SettingEntry,
    SettingField,
)
from bibliograph.schema import APP_MIGRATIONS
from bibliograph.settings_store import SettingsStore
from pydantic import JsonValue

FIELDS = (
    SettingField(id="url", labels={"en": "Address"}),
    SettingField(id="days", labels={"en": "Days"}, kind="number", default=7, minimum=1),
    SettingField(id="active", labels={"en": "Active"}, kind="boolean", default=False),
)


def test_settings(tmp_path: Path) -> None:
    def validate(values: Mapping[str, JsonValue]) -> None:
        if values["active"] and not values["url"]:
            raise InvalidRequest("The address is missing")

    store = SettingsStore(Database(tmp_path / "app.db", lambda: APP_MIGRATIONS), "example")
    settings = PluginSettings("example", store, FIELDS, validate=validate)
    assert settings.values() == {"url": "", "days": 7, "active": False}
    for wrong in ({"days": 0}, {"days": "3"}, {"days": True}, {"active": 1}, {"active": True}):
        with pytest.raises(InvalidRequest):
            settings.change({"days": 5, **wrong})
    with pytest.raises(NotFound):
        settings.change({"unknown": 1})
    assert settings.number("days") == 7

    settings.change({"url": " https://example.org ", "active": True})
    assert settings.text("url") == "https://example.org"
    assert settings.flag("active")
    store.set("days", "from an earlier version")
    assert settings.number("days") == 7


def test_return_to_the_default(tmp_path: Path) -> None:
    def validate(values: Mapping[str, JsonValue]) -> None:
        if values["active"] and not values["url"]:
            raise InvalidRequest("The address is missing")

    store = SettingsStore(Database(tmp_path / "app.db", lambda: APP_MIGRATIONS), "example")
    settings = PluginSettings("example", store, FIELDS, validate=validate)
    settings.change({"url": "https://example.org", "days": 7, "active": True})
    assert settings.stored() == ["url", "days", "active"]
    with pytest.raises(InvalidRequest):
        settings.change({"url": None})
    settings.change({"url": None, "active": None})
    assert settings.values() == {"url": "", "days": 7, "active": False}
    assert settings.stored() == ["days"]

    newer = (FIELDS[0], FIELDS[1].model_copy(update={"default": 30}), FIELDS[2])
    settings = PluginSettings("example", store, newer)
    assert settings.number("days") == 7
    settings.change({"days": None})
    assert settings.number("days") == 30


KNOWN = SettingEntry(id="first", values={"name": "First", "url": "https://example.org"})
SHOPS = SettingField(
    id="shops",
    labels={"en": "Shops"},
    kind="list",
    entries=EntryList(
        fields=[
            EntryField(id="name", labels={"en": "Name"}, required=True),
            EntryField(id="url", labels={"en": "Address"}),
        ],
        add={"en": "Add a shop"},
        edit={"en": "Edit the shop"},
        known=[KNOWN, SettingEntry(id="second", values={"name": "Second"}, enabled=False)],
    ),
)


def test_lists(tmp_path: Path) -> None:
    store = SettingsStore(Database(tmp_path / "app.db", lambda: APP_MIGRATIONS), "example")
    settings = PluginSettings("example", store, [SHOPS])
    assert [(entry.id, entry.enabled) for entry in settings.entries("shops")] == [("first", True), ("second", False)]
    assert settings.stored() == []

    own: dict[str, JsonValue] = {"id": "own-1", "values": {"name": "Own"}, "enabled": True}
    settings.change({"shops": {"own": [own], "enabled": {"first": False, "own-1": False}}})
    assert [(entry.id, entry.enabled) for entry in settings.entries("shops")] == [
        ("first", False),
        ("second", False),
        ("own-1", False),
    ]
    wrong: list[JsonValue] = [
        "First | https://example.org",
        {"own": [own, own]},
        {"own": [{**own, "id": "first"}]},
        {"own": [{**own, "id": "Own/1"}]},
        {"own": [{**own, "values": {"name": " "}}]},
        {"own": [{**own, "values": {"name": "Own", "unknown": ""}}]},
        {"own": [{**own, "values": {"name": "a" * 3000}}]},
        {"enabled": {"first": "no"}},
        {"known": []},
    ]
    for value in wrong:
        with pytest.raises(InvalidRequest):
            settings.change({"shops": value})
    # What an earlier version has stored
    store.set("shops", "First | https://example.org")
    assert [entry.enabled for entry in settings.entries("shops")] == [True, False]


def test_functions_for_entries_belong_to_their_description(tmp_path: Path) -> None:
    store = SettingsStore(Database(tmp_path / "app.db", lambda: APP_MIGRATIONS), "example")
    functions = EntryFunctions(look_up=lambda entry: LookUp(message={"en": "Found"}))
    with pytest.raises(ValueError, match="look_up"):
        PluginSettings("example", store, [SHOPS], entry_functions={"shops": functions})
    with pytest.raises(ValueError, match="entries"):
        SettingField(id="shops", labels={"en": "Shops"}, kind="list")


def test_entries_in_the_order_of_administrators(tmp_path: Path) -> None:
    known = [SettingEntry(id=name, values={"name": name}) for name in ("a_1", "b", "c")]
    entries = EntryList(
        fields=[EntryField(id="name", labels={"en": "Name"})], known=known, can_switch=False, can_sort=True
    )
    field = SettingField(id="shops", labels={"en": "Shops"}, kind="list", entries=entries)
    settings = PluginSettings(
        "shop", SettingsStore(Database(tmp_path / "app.db", lambda: APP_MIGRATIONS), "shop"), [field]
    )

    def order() -> list[str]:
        return [entry.id for entry in settings.entries("shops")]

    assert order() == ["a_1", "b", "c"]
    # An entry can be gone for a while, and new ones come last
    settings.change({"shops": {"order": ["c", "gone", "a_1"]}})
    assert order() == ["c", "a_1", "b"]
    own: JsonValue = {"id": "own", "values": {"name": "Own"}, "enabled": True}
    wrong: list[JsonValue] = [{"order": ["a_1", "a_1"]}, {"order": [1]}, {"enabled": {"b": False}}, {"own": [own]}]
    for value in wrong:
        with pytest.raises(InvalidRequest):
            settings.change({"shops": value})
