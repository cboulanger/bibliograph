"""The core knows no plugin, and plugins use only the documented interface of the core and the plugins they depend on.

These rules make it possible to delete the directory of a plugin without any other change.
"""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from bibliograph.runtime.manifest import read_manifest

ROOT = Path(__file__).parents[2]
PLUGINS = {path.parent.name: read_manifest(path.parent) for path in sorted(ROOT.glob("plugins/*/plugin.toml"))}

CORE = [
    "server/bibliograph/**/*.py",
    "server/tests/*.py",
    "client/source/**/*.js",
    "client/source/**/*.po",
    "client/*.js*",
    "tests/**/*.py",
    "tests/**/*.js",
    "*.py",
    "*.js*",
    "*.toml",
]
CLIENT_API = {
    "api",
    "annotation",
    "declare",
    "Plugin",
    "Window",
    "SplitButton",
    "AddressPart",
    "StateValue",
    "Visit",
    "Context",
    "plugins",
}
"""Classes in the namespace `bibliograph` that the client part of a plugin may use"""

PLUGIN_REFERENCE = re.compile(r"plugins[./]([a-z][a-z0-9_]*)(?![\w-])")
CORE_REFERENCE = re.compile(r"\bbibliograph\.([A-Za-z]+)")


def mentioned_plugins(path: Path) -> set[str]:
    return PLUGINS.keys() & set(PLUGIN_REFERENCE.findall(path.read_text(encoding="utf-8")))


def imported_modules(path: Path) -> Iterator[str]:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            yield node.module


def test_core_refers_to_no_plugin() -> None:
    optional = {plugin_id for plugin_id, manifest in PLUGINS.items() if not manifest.required}
    files = {path for pattern in CORE for path in ROOT.glob(pattern)}
    assert len(files) > 30, "The patterns do not find the core"
    found = {str(path.relative_to(ROOT)): ids for path in files if (ids := mentioned_plugins(path) & optional)}
    assert not found


@pytest.mark.parametrize("plugin_id", PLUGINS)
def test_extensions_exist(plugin_id: str) -> None:
    names = {path.name for path in (ROOT / "plugins" / plugin_id / "extensions").glob("*.js")}
    assert PLUGINS[plugin_id].extensions.keys() <= names


@pytest.mark.parametrize("plugin_id", PLUGINS)
def test_plugin_uses_only_what_it_may(plugin_id: str) -> None:
    directory = ROOT / "plugins" / plugin_id
    dependencies = PLUGINS[plugin_id].dependencies
    allowed = {plugin_id, *dependencies.required, *dependencies.late, *dependencies.optional}
    problems = []
    for path in directory.glob("server/**/*.py"):
        for module in imported_modules(path):
            first, *rest = module.split(".")
            if first == "bibliograph" and rest != ["plugin_api"]:
                problems.append(f"{path.name}: {module} is not part of the plugin API")
            if first == "bibliograph_plugins" and rest[:1] != [plugin_id]:
                problems.append(f"{path.name}: {module} belongs to another plugin")
    for path in [*directory.glob("client/source/class/**/*.js"), *directory.glob("extensions/*.js")]:
        text = path.read_text(encoding="utf-8")
        needed = PLUGINS[plugin_id].extensions.get(path.name, []) if path.parent.name == "extensions" else []
        problems += [
            f"{path.name}: plugin {name} is no dependency" for name in mentioned_plugins(path) - {*allowed, *needed}
        ]
        problems += [f"{path.name}: bibliograph.{name}" for name in set(CORE_REFERENCE.findall(text)) - CLIENT_API]
    assert not problems
