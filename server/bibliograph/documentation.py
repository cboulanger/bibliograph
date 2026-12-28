"""The version of the application, and the files that explain this version to its users."""

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from bibliograph.config import Settings
from bibliograph.runtime.manifest import README, Category

if TYPE_CHECKING:
    from bibliograph.runtime.manager import Entry

REPOSITORY = "https://github.com/cboulanger/bibliograph"
"""Address of the source code"""

COMMIT = re.compile(r"[0-9a-f]{7,64}")


@dataclass(frozen=True)
class AppVersion:
    """The version that is running."""

    number: str
    """For example `4.0.0`, or `4.0.0-dev` between releases"""
    commit: str
    """Hash of the commit from which the image was built, or empty if it is not known, as during development"""
    date: str
    """Date of this commit, such as `2026-12-28`, or empty"""

    @classmethod
    def read(cls, settings: Settings) -> "AppVersion":
        """Read the number from `package.json`, where semantic-release writes it, and the rest from the settings."""
        try:
            number = str(json.loads(settings.package_file.read_text(encoding="utf-8"))["version"])
        except (OSError, ValueError, KeyError, TypeError):
            number = ""
        commit = settings.commit if COMMIT.fullmatch(settings.commit) else ""
        return cls(number, commit, settings.commit_date if commit else "")


@dataclass(frozen=True)
class DocumentedPlugin:
    """An installed plugin with a README."""

    id: str
    name: str
    version: str
    category: Category
    is_running: bool
    repository: str
    """Address of the source code, or empty"""
    pages: tuple[str, ...]
    """Paths of the Markdown files in its directory `docs`, sorted, for `Documentation.file`. Often there are none"""

    @property
    def readme(self) -> str:
        """Path of the README, for `Documentation.file`."""
        return f"plugins/{self.id}/{README}"


class Documentation:
    """Gives access to the documentation by the paths that the files have in the repository.

    So a link between two files works at GitHub and in the application. Plugins from elsewhere have such a path too.
    """

    def __init__(self, settings: Settings, entries: Callable[[], Sequence["Entry"]]):
        """
        Args:
            settings: Where the files are
            entries: Returns the installed plugins
        """
        self.version = AppVersion.read(settings)
        self._settings = settings
        self._entries = entries

    def plugins(self) -> list[DocumentedPlugin]:
        """The installed plugins that have a README and a valid manifest, sorted by name."""
        plugins = [
            DocumentedPlugin(
                id=entry.id,
                name=entry.manifest.name,
                version=entry.manifest.version,
                category=entry.manifest.category,
                is_running=entry.is_running,
                repository=entry.manifest.repository,
                pages=tuple(
                    f"plugins/{entry.id}/{file.relative_to(entry.directory).as_posix()}"
                    for file in sorted(entry.directory.glob("docs/**/*.md"))
                ),
            )
            for entry in self._entries()
            if entry.manifest is not None and entry.readme is not None
        ]
        return sorted(plugins, key=lambda plugin: plugin.name.casefold())

    def file(self, path: str) -> Path | None:
        """A file below `docs` or in the directory of a plugin, or None if there is no such file.

        Args:
            path: Path in the repository, such as `docs/user-manual/index.md` or `plugins/<id>/README.md`. It can come
                from a request: it cannot lead out of these directories
        """
        first, *rest = PurePosixPath(path).parts or ("",)
        if not rest or ".." in rest or "\0" in path:
            return None
        directories: list[Path] = []
        if first == "docs":
            directories = [self._settings.docs_dir]
        elif first == "plugins" and rest == [README]:
            directories = list(self._settings.plugin_dirs)
        elif first == "plugins":
            directories = [entry.directory for entry in self._entries() if entry.id == rest[0]]
            rest = rest[1:]
        for directory in directories:
            file = directory.joinpath(*rest).resolve()
            if file.is_relative_to(directory.resolve()) and file.is_file():
                return file
        return None
