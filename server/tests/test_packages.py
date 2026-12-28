"""Plugins name the packages that they use, and do not start without them."""

import re
import sys
import tomllib
from importlib.metadata import packages_distributions, version
from pathlib import Path

import pytest
from bibliograph.runtime.manager import Status
from bibliograph.runtime.manifest import read_manifest
from bibliograph.runtime.packages import check_packages, describe_unmet
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from conftest import StartApp

ROOT = Path(__file__).parents[2]
PLUGINS = {path.parent.name: read_manifest(path.parent) for path in sorted(ROOT.glob("plugins/*/plugin.toml"))}
IMPORT = re.compile(r"^ *(?:from|import) ([A-Za-z_]\w*)", re.MULTILINE)
PROVIDED = {"fastapi", "pydantic"}
"""What every plugin can use, because the plugin API is made of it"""


@pytest.mark.parametrize("plugin_id", PLUGINS)
def test_plugin_names_its_python_packages(plugin_id: str) -> None:
    names = packages_distributions()
    used = {
        canonicalize_name(names.get(module, [module])[0])
        for path in (ROOT / "plugins" / plugin_id).glob("server/**/*.py")
        for module in IMPORT.findall(path.read_text(encoding="utf-8"))
        if module not in sys.stdlib_module_names and not module.startswith("bibliograph")
    }
    declared = {canonicalize_name(Requirement(each).name) for each in PLUGINS[plugin_id].packages.python}
    assert used - PROVIDED == declared


def test_the_installation_contains_all_packages() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    installed = {str(Requirement(each)) for each in project["dependencies"]}
    needed = {str(Requirement(each)) for manifest in PLUGINS.values() for each in manifest.packages.python}
    assert needed <= installed


@pytest.mark.parametrize("plugin_id", [plugin_id for plugin_id, each in PLUGINS.items() if each.packages.node])
def test_node_packages_are_those_in_the_client(plugin_id: str) -> None:
    texts = [path.read_text(encoding="utf-8") for path in (ROOT / "plugins" / plugin_id / "client").rglob("README.md")]
    for name, number in PLUGINS[plugin_id].packages.node.items():
        assert any(name in text and number in text for text in texts), f"No README tells about {name} {number}"


def test_requirements_are_compared_with_the_environment() -> None:
    installed = version("pydantic")
    packages = check_packages(
        ["pydantic>=2", "Pydantic<2", "no-such-package>=1", "other; python_version<'3'", "fastapi[no-such-extra]"]
    )
    assert [(each.installed, each.is_met) for each in packages[:3]] == [
        (installed, True),
        (installed, False),
        (None, False),
    ]
    assert len(packages) == 4
    assert packages[3].is_met
    assert describe_unmet(packages) == f"Pydantic<2 (installed: {installed}), no-such-package>=1 (not installed)"


def test_a_plugin_without_its_packages_does_not_start(start_app: StartApp, tmp_path: Path) -> None:
    def write(plugin_id: str, manifest: str) -> None:
        directory = tmp_path / "plugins" / plugin_id
        directory.mkdir(parents=True)
        (directory / "plugin.toml").write_text(f'id = "{plugin_id}"\nname = "A"\nversion = "1"\napi = 1\n{manifest}')

    write("a", '[packages]\npython = ["no-such-package"]\nnode = { "@scope/name" = "^1.2" }')
    write("b", '[dependencies]\nrequired = ["a"]')
    write("c", '[packages]\npython = ["pydantic>=2"]')
    write("d", '[packages]\npython = ["not a requirement"]')
    write("e", '[packages]\nnode = { "Not a name" = "1" }')
    app = start_app(plugin_dirs=(tmp_path / "plugins",))
    a, b, c, d, e = app.login("admin").get("/api/v1/plugins").json()
    assert [each["status"] for each in (a, b, c, d, e)] == [
        Status.FAILED,
        Status.BLOCKED,
        Status.RUNNING,
        Status.FAILED,
        Status.FAILED,
    ]
    assert a["error"] == "These Python packages are needed: no-such-package (not installed)"
    assert a["python_packages"] == [{"requirement": "no-such-package", "installed": None, "is_met": False}]
    assert a["node_packages"] == {"@scope/name": "^1.2"}
    assert c["python_packages"] == [{"requirement": "pydantic>=2", "installed": version("pydantic"), "is_met": True}]
