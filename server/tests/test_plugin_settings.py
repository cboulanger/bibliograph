from collections.abc import Mapping
from pathlib import Path

import pytest
from bibliograph.database import Database
from bibliograph.errors import InvalidRequest, NotFound
from bibliograph.plugin_settings import PluginSettings, SettingField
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
