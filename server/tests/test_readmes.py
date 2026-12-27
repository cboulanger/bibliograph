"""Each plugin explains itself in a README, which the plugin manager shows."""

import re
import tomllib
from pathlib import Path

import pytest
from bibliograph.readme import readme_html
from bibliograph.runtime.manifest import Category

from conftest import StartApp

ROOT = Path(__file__).parents[2]
DIRECTORIES = [
    path.parent for path in sorted([*ROOT.glob("plugins/*/plugin.toml"), *ROOT.glob("tests/plugins/*/plugin.toml")])
]
LINK = re.compile(r"\]\(([^)\s]+)\)")


@pytest.mark.parametrize("directory", DIRECTORIES, ids=lambda directory: directory.name)
def test_plugin_is_described(directory: Path) -> None:
    manifest = tomllib.loads((directory / "plugin.toml").read_text(encoding="utf-8"))
    assert manifest.get("category") in {category.value for category in Category if category is not Category.OTHER}
    path = directory.relative_to(ROOT).as_posix()
    assert manifest["repository"] == f"https://github.com/cboulanger/bibliograph/tree/main/{path}"
    text = (directory / "README.md").read_text(encoding="utf-8")
    assert text.startswith(f"# {manifest['name']}\n")
    # The plugin manager opens these links itself. Other relative links would lead nowhere there
    links = [link for link in LINK.findall(text) if not link.startswith("https://")]
    assert [link for link in links if not re.fullmatch(r"\.\./[a-z0-9_]+/README\.md", link)] == []


def write_plugin(directory: Path, manifest: str = "", readme: str | None = None) -> None:
    directory.mkdir(parents=True)
    (directory / "plugin.toml").write_text(f'id = "{directory.name}"\nname = "<A>"\nversion = "1"\napi = 1\n{manifest}')
    if readme is not None:
        (directory / "README.md").write_text(readme)


def test_plugins_have_category_and_readme(start_app: StartApp, tmp_path: Path) -> None:
    plugins = tmp_path / "plugins"
    write_plugin(plugins / "a", 'category = "services"', "# Title\n\n[b](../b/README.md)")
    write_plugin(plugins / "b")
    write_plugin(plugins / "c", 'category = "unknown"')
    app = start_app(plugin_dirs=(plugins,))
    admin = app.login("admin")
    a, b, c = admin.get("/api/v1/plugins").json()
    assert (a["category"], a["has_readme"]) == ("services", True)
    assert (b["category"], b["has_readme"]) == ("other", False)
    assert (c["category"], c["status"]) == ("other", "failed")
    assert "category" in c["error"]

    address = "/api/v1/plugins/a/readme"
    html = admin.get(address).json()["html"]
    assert "<h1>Title</h1>" in html
    assert '<a href="../b/README.md">b</a>' in html
    for missing in ("b", "unknown"):
        assert admin.get(f"/api/v1/plugins/{missing}/readme").status_code == 404
    assert app.add_user("ann").get(address).status_code == 403


def test_only_safe_addresses_of_repositories(start_app: StartApp, tmp_path: Path) -> None:
    plugins = tmp_path / "plugins"
    write_plugin(plugins / "a", 'repository = "https://example.org/a"')
    write_plugin(plugins / "b", 'repository = "javascript:alert(1)"')
    a, b = start_app(plugin_dirs=(plugins,)).login("admin").get("/api/v1/plugins").json()
    assert a["repository"] == "https://example.org/a"
    assert (b["repository"], b["status"]) == ("", "failed")


def test_readme_cannot_run_scripts_or_load_images() -> None:
    markdown = "<script>alert(1)</script>\n\n[x](javascript:alert(1))\n\n![y](https://example.org/y.png)\n\n| a |\n| --- |\n| b |"
    html = readme_html(markdown)
    assert "<script" not in html
    assert "javascript:alert(1)" in html
    assert 'href="javascript' not in html
    assert "<img" not in html
    assert "<td>b</td>" in html
