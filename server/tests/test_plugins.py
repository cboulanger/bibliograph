"""The runtime, tried with small plugins that the tests write to a directory."""

import time
from pathlib import Path

import pytest
from bibliograph.runtime.manager import Status
from bibliograph.testing import RunningApp

from conftest import StartApp

LOGGING_PLUGIN = """
from bibliograph.plugin_api import Plugin as Base, on_start, get
from pathlib import Path

class Plugin(Base):
    @on_start
    async def start(self):
        self.log("start")
        self.context.on_stop(lambda: self.log("stop"))

    def log(self, text):
        with (Path(__file__).parents[2] / "log").open("a") as file:
            file.write(f"{text} {self.context.plugin_id}\\n")

    @get("/ping")
    def ping(self) -> str:
        return "pong"
"""


class Plugins:
    """Writes plugins to a directory."""

    def __init__(self, directory: Path):
        self.directory = directory
        directory.mkdir()

    def add(self, plugin_id: str, manifest: str = "", dependencies: str = "", server: str = LOGGING_PLUGIN) -> None:
        plugin = self.directory / plugin_id
        (plugin / "server").mkdir(parents=True)
        (plugin / "plugin.toml").write_text(
            f'id = "{plugin_id}"\nname = "{plugin_id}"\nversion = "1"\napi = 1\n{manifest}\n[dependencies]\n{dependencies}'
        )
        (plugin / "server" / "__init__.py").write_text(server)

    def log(self) -> list[str]:
        file = self.directory / "log"
        lines = file.read_text().splitlines() if file.exists() else []
        file.unlink(missing_ok=True)
        return lines


@pytest.fixture
def plugins(tmp_path: Path) -> Plugins:
    return Plugins(tmp_path / "plugins")


def status(app: RunningApp) -> dict[str, Status]:
    return {plugin_id: entry.status for plugin_id, entry in app.core.plugins.entries.items()}


def switch(app: RunningApp, plugin_id: str, enabled: bool) -> int:
    return app.login("admin").put(f"/api/v1/plugins/{plugin_id}", json={"enabled": enabled}).status_code


def test_starts_without_plugins(start_app: StartApp, plugins: Plugins) -> None:
    app = start_app(plugin_dirs=(plugins.directory, plugins.directory / "missing"))
    assert app.login("admin").get("/api/v1/plugins").json() == []


def test_order_and_switching(start_app: StartApp, plugins: Plugins) -> None:
    plugins.add("a", dependencies='required = ["b"]')
    plugins.add("b", dependencies='optional = ["c", "missing"]')
    plugins.add("c")
    app = start_app(plugin_dirs=(plugins.directory,))
    assert plugins.log() == ["start c", "start b", "start a"]
    user = app.add_user("ann")
    assert user.get("/api/v1/plugins/a/ping").json() == "pong"
    assert app.client.get("/api/v1/plugins/a/ping").status_code == 401
    assert "/api/v1/plugins/a/ping" in user.get("/api/v1/openapi.json").json()["paths"]

    # Those that need it stop first
    assert switch(app, "b", False) == 204
    assert plugins.log() == ["stop a", "stop b"]
    assert status(app) == {"a": Status.BLOCKED, "b": Status.STOPPED, "c": Status.RUNNING}
    assert user.get("/api/v1/plugins/a/ping").status_code == 404
    assert "/api/v1/plugins/a/ping" not in user.get("/api/v1/openapi.json").json()["paths"]
    assert [plugin["id"] for plugin in user.get("/api/v1/active-plugins").json()] == ["c"]

    # Both come back, and an optional dependency can go
    assert switch(app, "b", True) == 204
    assert switch(app, "c", False) == 204
    assert plugins.log() == ["start b", "start a", "stop c"]
    assert user.get("/api/v1/plugins/a/ping").json() == "pong"
    assert switch(app, "unknown", True) == 404


def test_choice_survives_a_restart(start_app: StartApp, plugins: Plugins) -> None:
    plugins.add("a")
    plugins.add("b", manifest="enabled = false")
    first = start_app(plugin_dirs=(plugins.directory,))
    assert status(first) == {"a": Status.RUNNING, "b": Status.STOPPED}
    switch(first, "a", False)
    switch(first, "b", True)
    assert status(start_app(plugin_dirs=(plugins.directory,))) == {"a": Status.STOPPED, "b": Status.RUNNING}


def test_required_plugins_stay_on(start_app: StartApp, plugins: Plugins) -> None:
    plugins.add("a", manifest="required = true")
    app = start_app(plugin_dirs=(plugins.directory,))
    assert switch(app, "a", False) == 409
    assert status(app) == {"a": Status.RUNNING}


def test_what_required_plugins_need_stays_on(start_app: StartApp, plugins: Plugins) -> None:
    plugins.add("a", manifest="required = true", dependencies='required = ["b"]')
    plugins.add("b", manifest="enabled = false", dependencies='late = ["c"]\noptional = ["d"]')
    plugins.add("c")
    plugins.add("d")
    app = start_app(plugin_dirs=(plugins.directory,))
    assert set(status(app).values()) == {Status.RUNNING}
    infos = app.login("admin").get("/api/v1/plugins").json()
    assert {info["id"]: info["required"] for info in infos} == {"a": True, "b": True, "c": True, "d": False}
    assert (infos[1]["needs"], infos[1]["optional"]) == (["c"], ["d"])
    assert switch(app, "b", False) == 409
    assert switch(app, "c", False) == 409
    assert switch(app, "d", False) == 204


def test_switching_on_with_what_is_needed(start_app: StartApp, plugins: Plugins) -> None:
    plugins.add("a", manifest="enabled = false", dependencies='required = ["b"]')
    plugins.add("b", manifest="enabled = false", dependencies='late = ["c"]')
    plugins.add("c", manifest="enabled = false")
    plugins.add("d", manifest="enabled = false")
    app = start_app(plugin_dirs=(plugins.directory,))
    # Without those that it needs, it waits
    assert switch(app, "a", True) == 204
    assert status(app) == {"a": Status.BLOCKED, "b": Status.STOPPED, "c": Status.STOPPED, "d": Status.STOPPED}
    request = {"enabled": True, "with_needed": True}
    assert app.login("admin").put("/api/v1/plugins/a", json=request).status_code == 204
    assert status(app) == {"a": Status.RUNNING, "b": Status.RUNNING, "c": Status.RUNNING, "d": Status.STOPPED}

    # Switching off the last one stops all that need it, directly or not, and they come back with it
    assert switch(app, "c", False) == 204
    assert status(app) == {"a": Status.BLOCKED, "b": Status.BLOCKED, "c": Status.STOPPED, "d": Status.STOPPED}
    assert switch(app, "c", True) == 204
    assert status(app)["a"] is Status.RUNNING


def test_late_dependencies(start_app: StartApp, plugins: Plugins) -> None:
    plugins.add("a", dependencies='late = ["b"]')
    plugins.add("b", dependencies='required = ["a"]')
    app = start_app(plugin_dirs=(plugins.directory,))
    assert plugins.log() == ["start a", "start b"]
    switch(app, "b", False)
    assert plugins.log() == ["stop b", "stop a"]


def test_failures_stay_local(start_app: StartApp, plugins: Plugins) -> None:
    plugins.add(
        "broken", server=LOGGING_PLUGIN + '\n    @on_start\n    def later(self):\n        raise ValueError("no")'
    )
    plugins.add("syntax", server="class")
    plugins.add("empty", server="")
    plugins.add("dependent", dependencies='required = ["broken"]')
    plugins.add("x", dependencies='required = ["y"]')
    plugins.add("y", dependencies='optional = ["x"]')
    plugins.add("old", server="")
    (plugins.directory / "old" / "plugin.toml").write_text('id = "old"\nname = "Old"\nversion = "1"\napi = 0')
    plugins.add("fine")
    app = start_app(plugin_dirs=(plugins.directory,))
    assert status(app) == {
        "broken": Status.FAILED,
        "syntax": Status.FAILED,
        "empty": Status.FAILED,
        "dependent": Status.BLOCKED,
        "x": Status.FAILED,
        "y": Status.FAILED,
        "old": Status.FAILED,
        "fine": Status.RUNNING,
    }
    # What the broken plugin had done before the error was undone
    assert plugins.log() == ["start broken", "stop broken", "start fine"]
    entries = app.core.plugins.entries
    assert entries["broken"].error == "ValueError: no"
    assert "x → y → x" in entries["x"].error
    assert "version 0" in entries["old"].error


def test_services(start_app: StartApp, plugins: Plugins) -> None:
    server = """
from bibliograph.plugin_api import ExternalUser, LoginProvider, Plugin as Base, provides

class Provider(LoginProvider):
    def authenticate(self, username, password):
        return ExternalUser(username, "Eve") if password == "secret" else None

class Plugin(Base):
    @provides(LoginProvider)
    def provider(self):
        return Provider()
"""
    plugins.add("directory", server=server)
    app = start_app(plugin_dirs=(plugins.directory,))
    login = {"username": "eve", "password": "secret"}
    assert app.client.post("/api/v1/session", json=login).json()["user"]["name"] == "Eve"
    switch(app, "directory", False)
    assert app.client.post("/api/v1/session", json=login).status_code == 401


def test_jobs_of_a_stopped_plugin_are_cancelled(start_app: StartApp, plugins: Plugins) -> None:
    server = """
import asyncio
from bibliograph.plugin_api import CurrentUser, Job, JobContext, Plugin as Base, job, post

class Plugin(Base):
    @post("/wait")
    async def start(self, user: CurrentUser) -> Job:
        return await self.context.submit_job("wait", None, user)

    @job("wait")
    async def wait(self, job: JobContext) -> None:
        await asyncio.sleep(60)
"""
    plugins.add("slow", server=server)
    app = start_app(plugin_dirs=(plugins.directory,))
    user = app.add_user("ann")
    job = user.post("/api/v1/plugins/slow/wait").json()
    url = f"/api/v1/jobs/{job['id']}"

    def wait_for(expected: str) -> None:
        deadline = time.monotonic() + 10
        while (current := user.get(url).json()["status"]) != expected:
            assert time.monotonic() < deadline, current
            time.sleep(0.05)

    wait_for("active")
    assert app.login("admin").get("/api/v1/jobs").status_code == 200
    # Jobs start only through the routes of plugins, which check the rights
    assert user.post("/api/v1/jobs", json={"type": "slow.wait"}).status_code == 400
    switch(app, "slow", False)
    wait_for("cancelled")


def test_extensions(start_app: StartApp, plugins: Plugins) -> None:
    plugins.add("a")
    extensions = plugins.directory / "a" / "extensions"
    extensions.mkdir()
    (extensions / "button.js").write_text("export default class {}")
    app = start_app(plugin_dirs=(plugins.directory,))
    user = app.add_user("ann")
    [plugin] = user.get("/api/v1/active-plugins").json()
    url = "/api/v1/extensions/a/button.js"
    assert plugin["extensions"] == [{"url": url, "needs": []}]
    response = user.get(url)
    assert response.headers["content-type"].startswith("text/javascript")
    assert app.client.get(url).status_code == 401
    assert user.get("/api/v1/extensions/a/%2e%2e/plugin.toml").status_code == 404
    switch(app, "a", False)
    assert user.get(url).status_code == 404


def test_extensions_that_need_other_plugins(start_app: StartApp, plugins: Plugins) -> None:
    plugins.add("a", dependencies='[extensions]\n"more.js" = ["b"]')
    # "b" depends on "a", which is no circle, because only the extension of "a" needs "b"
    plugins.add("b", manifest="enabled = false", dependencies='required = ["a"]')
    extensions = plugins.directory / "a" / "extensions"
    extensions.mkdir()
    for name in ("more.js", "always.js"):
        (extensions / name).write_text("export default class {}")
    app = start_app(plugin_dirs=(plugins.directory,))
    user = app.add_user("ann")

    def loaded() -> dict[str, list[str]]:
        found = {plugin["id"]: plugin["extensions"] for plugin in user.get("/api/v1/active-plugins").json()}
        return {each["url"].rpartition("/")[2]: each["needs"] for each in found["a"]}

    assert loaded() == {"always.js": []}
    switch(app, "b", True)
    assert loaded() == {"always.js": [], "more.js": ["b"]}
