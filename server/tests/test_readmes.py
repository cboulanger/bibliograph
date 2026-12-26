"""Each plugin explains itself in a README, which the plugin manager shows."""

import re
import tomllib
from pathlib import Path

import pytest
from bibliograph.readme import readme_page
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
    text = (directory / "README.md").read_text(encoding="utf-8")
    assert text.startswith(f"# {manifest['name']}\n")
    # The plugin manager serves only the README files, so other relative links would lead nowhere there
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

    address = "/api/v1/plugins/a/README.md"
    response = admin.get(address)
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["content-security-policy"].startswith("default-src 'none'")
    assert "<title>&lt;A&gt;</title>" in response.text
    assert "<h1>Title</h1>" in response.text
    assert '<a href="../b/README.md">b</a>' in response.text
    for missing in ("b", "unknown"):
        assert admin.get(f"/api/v1/plugins/{missing}/README.md").status_code == 404
    assert app.add_user("ann").get(address).status_code == 403


def test_readme_cannot_run_scripts() -> None:
    page = readme_page("A", "<script>alert(1)</script>\n\n[x](javascript:alert(1))\n\n| a |\n| --- |\n| b |")
    assert "<script" not in page
    assert "href" not in page
    assert "<td>b</td>" in page
