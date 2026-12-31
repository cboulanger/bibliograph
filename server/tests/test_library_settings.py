from collections.abc import Mapping
from pathlib import Path

import pytest
from bibliograph.database import Database
from bibliograph.errors import InvalidRequest, NotFound
from bibliograph.libraries import Libraries
from bibliograph.library_settings import LibrarySettings, LibrarySettingsStore, LibraryValues
from bibliograph.plugin_settings import PluginSettings, SettingField, SettingOption
from bibliograph.schema import APP_MIGRATIONS
from bibliograph.secret_store import SecretStore
from bibliograph.settings_store import SettingsStore
from pydantic import JsonValue

FIELDS = (
    SettingField(id="address", labels={"en": "Address"}),
    SettingField(
        id="mode",
        labels={"en": "Mode"},
        kind="choice",
        default="slow",
        options=[SettingOption(value=value, labels={"en": value}) for value in ("slow", "fast")],
    ),
    SettingField(id="key", labels={"en": "Key"}, kind="secret", only_if={"mode": ["fast"]}),
)


def test_settings_of_libraries(tmp_path: Path) -> None:
    def validate(present: LibraryValues, changes: Mapping[str, JsonValue]) -> None:
        if changes.get("mode") == "fast" and "key" not in changes and not present.secret("key"):
            raise InvalidRequest("The key is missing")

    database = Database(tmp_path / "app.db", lambda: APP_MIGRATIONS)
    database.migrate()
    secrets = SecretStore(database, tmp_path, "")
    libraries = Libraries(
        database, tmp_path / "libraries", list, lambda library, forever: secrets.forget_library(library)
    )
    libraries.add("one", "One")
    libraries.add("two", "Two")
    changed: list[str] = []
    store = LibrarySettingsStore(database, secrets, "example")
    settings = LibrarySettings("example", store, FIELDS, validate=validate, changed=changed.append)
    assert settings.of("one").values() == {"address": "", "mode": "slow"}

    wrong: list[dict[str, JsonValue]] = [{"mode": "other"}, {"mode": "fast"}, {"key": ""}, {"key": 1}, {"address": 1}]
    for values in wrong:
        with pytest.raises(InvalidRequest):
            settings.change("one", {"address": "changed", **values})
    with pytest.raises(NotFound):
        settings.change("one", {"unknown": 1})
    assert settings.of("one").text("address") == "" and not changed

    settings.change("one", {"address": " here ", "mode": "fast", "key": "very secret"})
    now = settings.of("one")
    assert (now.text("address"), now.secret("key"), now.stored_secrets()) == ("here", "very secret", ["key"])
    assert "very secret" not in str(now.values())
    assert settings.of("two").values() == {"address": "", "mode": "slow"} and not settings.of("two").secret("key")
    assert changed == ["one"]

    settings.change("one", {"key": None, "mode": "slow"})
    assert not settings.of("one").stored_secrets()
    assert settings.of("one").stored() == ["address", "mode"]
    settings.change("one", {"address": None})
    assert settings.of("one").values() == {"address": "", "mode": "slow"}
    assert settings.of("one").stored() == ["mode"]
    settings.change("one", {"key": "another"})
    libraries.delete("one")
    libraries.add("one", "Another library with this ID")
    assert not settings.of("one").stored_secrets() and not settings.of("one").text("address")


def test_secrets_are_not_settings_of_the_installation(tmp_path: Path) -> None:
    store = SettingsStore(Database(tmp_path / "app.db", lambda: APP_MIGRATIONS), "example")
    with pytest.raises(ValueError):
        PluginSettings("example", store, FIELDS)
