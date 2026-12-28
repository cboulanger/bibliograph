import json
from dataclasses import replace
from pathlib import Path

import pytest
from bibliograph.config import Settings
from bibliograph.documentation import AppVersion

from conftest import StartApp

COMMIT = "0123456789abcdef0123456789abcdef01234567"


def write_plugin(directory: Path, name: str, enabled: str = "true") -> None:
    (directory / "images").mkdir(parents=True)
    (directory / "plugin.toml").write_text(
        f'id = "{directory.name}"\nname = "{name}"\nversion = "1"\napi = 1\nenabled = {enabled}\n'
    )
    (directory / "README.md").write_text(f"# {name}\n")
    (directory / "images" / "a.png").write_text("image")


def test_version(tmp_path: Path) -> None:
    package = tmp_path / "package.json"
    settings = Settings(data_dir=tmp_path, package_file=package, commit=COMMIT, commit_date="2026-12-28")
    assert AppVersion.read(settings).number == ""
    package.write_text(json.dumps({"version": "4.1.0"}))
    assert AppVersion.read(settings) == AppVersion("4.1.0", COMMIT, "2026-12-28")
    # It becomes part of addresses
    assert AppVersion.read(replace(settings, commit="../x")) == AppVersion("4.1.0", "", "")
    # The version of the repository
    assert AppVersion.read(Settings(data_dir=tmp_path)).number.startswith("4.")


def test_version_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BIBLIOGRAPH_COMMIT", COMMIT)
    monkeypatch.setenv("BIBLIOGRAPH_COMMIT_DATE", "2026-12-28")
    version = AppVersion.read(Settings.from_environment())
    assert (version.commit, version.date) == (COMMIT, "2026-12-28")


def test_files_and_plugins(start_app: StartApp, tmp_path: Path) -> None:
    docs, plugins = tmp_path / "docs", tmp_path / "plugins"
    docs.mkdir()
    (docs / "page.md").write_text("page")
    (tmp_path / "secret.md").write_text("secret")
    (docs / "link.md").symlink_to(tmp_path / "secret.md")
    write_plugin(plugins / "b", "Second", enabled="false")
    write_plugin(plugins / "a", "first")
    (plugins / "README.md").write_text("all")
    documentation = start_app(plugin_dirs=(plugins,), docs_dir=docs).core.documentation

    assert [(plugin.id, plugin.is_running) for plugin in documentation.plugins()] == [("a", True), ("b", False)]
    for path, file in {
        "docs/page.md": docs / "page.md",
        "plugins/README.md": plugins / "README.md",
        documentation.plugins()[1].readme: plugins / "b" / "README.md",
        "plugins/a/images/a.png": plugins / "a" / "images" / "a.png",
    }.items():
        assert documentation.file(path) == file
    for path in (
        *("", "docs", "docs/", "docs/missing.md", "docs/../secret.md", "docs/link.md", "docs/\0", "/docs/page.md"),
        *(
            "plugins",
            "plugins/a",
            "plugins/c/README.md",
            "plugins/a/../b/README.md",
            "secret.md",
            str(docs / "page.md"),
        ),
    ):
        assert documentation.file(path) is None, path
