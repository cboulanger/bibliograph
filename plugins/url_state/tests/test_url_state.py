"""Which parts of the address are switched on."""

from typing import Any

import pytest
from bibliograph.testing import RunningApp

from conftest import StartApp

SETTINGS = "/api/v1/plugins/access_admin/plugin-settings"
PARTS = "/api/v1/plugins/url_state/parts"


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    return start_app("url_state", "references", "folders", "search", "access_admin")


def enabled(app: RunningApp) -> set[str]:
    return {part["id"] for part in app.login("admin").get(PARTS).json() if part["enabled"]}


def switch_off(app: RunningApp, *parts: str) -> None:
    value: dict[str, Any] = {"own": [], "enabled": dict.fromkeys(parts, False), "order": []}
    assert app.login("admin").put(f"{SETTINGS}/url_state", json={"parts": value}).status_code == 204


def test_all_parts_are_on_at_first(app: RunningApp) -> None:
    assert enabled(app) == {"project", "library", "folder", "list", "search", "item", "page"}


def test_users_need_the_parts(app: RunningApp) -> None:
    assert app.add_user("ann").get(PARTS).status_code == 200


def test_parts_that_need_others(app: RunningApp) -> None:
    switch_off(app, "item")
    assert enabled(app) == {"project", "library", "folder", "list", "search"}
    switch_off(app, "library")
    assert enabled(app) == {"project"}


def test_settings_name_the_parts_in_all_languages(app: RunningApp) -> None:
    [settings] = [each for each in app.login("admin").get(SETTINGS).json() if each["plugin"] == "url_state"]
    known = {entry["id"]: entry["labels"] for entry in settings["fields"][0]["entries"]["known"]}
    assert known["folder"] == {"en": "Folder", "de": "Ordner"}
    assert all(set(labels) >= {"en", "de"} for labels in known.values())


def test_only_parts_of_active_plugins(app: RunningApp) -> None:
    assert app.login("admin").put("/api/v1/plugins/search", json={"enabled": False}).status_code == 204
    assert "search" not in enabled(app)
