"""The manifest `plugin.toml` in the directory of a plugin."""

import tomllib
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from packaging.requirements import Requirement
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

PLUGIN_API_VERSION = 1
"""Increased when `bibliograph.plugin_api` or its counterpart in the client changes incompatibly"""

FILE_NAME = "plugin.toml"

README = "README.md"
"""Explains the plugin to administrators, in the directory of the plugin"""


class ManifestError(ValueError):
    """The manifest is missing something or contradicts itself."""


class Category(StrEnum):
    """What a plugin is for. The plugin manager groups plugins by it, in this order."""

    LIBRARY = "library"
    """Work with the content of libraries"""
    EXCHANGE = "exchange"
    """Content that leaves Bibliograph or comes in: files, citations, synchronization"""
    SERVICES = "services"
    """Data from services on the web"""
    INTERFACE = "interface"
    """Settings of the users and the look"""
    ADMINISTRATION = "administration"
    """Users, rights and maintenance"""
    DEVELOPMENT = "development"
    """Examples and tools for developers"""
    OTHER = "other"


class Visitors(StrEnum):
    """What a plugin does for visitors without an account, see `PublicAccess`."""

    ON = "on"
    """It works for them until an administrator decides otherwise. A required plugin always does"""
    OFF = "off"
    """It works for them if an administrator wants that"""


class Dependencies(BaseModel):
    """IDs of other plugins."""

    model_config = ConfigDict(extra="forbid")

    required: list[str] = []
    """Have to run, and start earlier"""
    late: list[str] = []
    """Have to run, but may start later, so that two plugins can depend on each other"""
    optional: list[str] = []
    """Start earlier if they are switched on"""


class Packages(BaseModel):
    """Packages of others that the plugin uses."""

    model_config = ConfigDict(extra="forbid")

    python: list[str] = []
    """Requirements as in `pyproject.toml`. Without them, the plugin does not start. What the core uses itself for its plugin
    API, FastAPI and Pydantic, needs no mention"""
    node: dict[
        Annotated[str, Field(pattern=r"^(@[a-z0-9._-]+/)?[a-z0-9._-]+$")], Annotated[str, Field(min_length=1)]
    ] = {}
    """npm packages in the client, with their versions as in `package.json`. The server does not need them"""

    @field_validator("python")
    @classmethod
    def _are_requirements(cls, value: list[str]) -> list[str]:
        for requirement in value:
            Requirement(requirement)
        return value


class Manifest(BaseModel):
    """Describes a plugin."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    """Also the name of the directory, the Python module and the qooxdoo namespace"""
    name: str
    version: str
    api: int
    """Version of the plugin API that the plugin was written for"""
    description: str = ""
    repository: str = Field(default="", pattern=r"^(https://\S+)?$")
    """Address of the source code. The plugin manager links it"""
    category: Category = Category.OTHER
    required: bool = False
    """Whether the application does not work without the plugin. It cannot be switched off"""
    enabled: bool = True
    """Whether the plugin runs until an administrator decides otherwise"""
    visitors: Visitors | None = None
    """Whether the plugin can work for visitors without an account. None: it cannot. All plugins that it needs have to state
    this too"""
    dependencies: Dependencies = Dependencies()
    packages: Packages = Packages()
    extensions: dict[str, list[str]] = {}
    """Client extensions that run only together with other plugins: file name in `extensions/`, and the IDs of these plugins.
    They are no `dependencies` of the plugin itself, so they may even depend on it"""


def read_manifest(directory: Path) -> Manifest:
    """Read and check the manifest of a plugin.

    Raises:
        ManifestError: If it is not valid
    """
    try:
        manifest = Manifest.model_validate(tomllib.loads((directory / FILE_NAME).read_text(encoding="utf-8")))
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as error:
        raise ManifestError(f"{FILE_NAME} is not valid: {error}") from error
    if manifest.id != directory.name:
        raise ManifestError(f"The ID '{manifest.id}' differs from the name of the directory '{directory.name}'")
    if manifest.id == "core":
        raise ManifestError("The ID 'core' is reserved")
    if manifest.api != PLUGIN_API_VERSION:
        raise ManifestError(f"Written for version {manifest.api} of the plugin API, this is {PLUGIN_API_VERSION}")
    return manifest
