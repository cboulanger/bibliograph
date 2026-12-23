"""The manifest `plugin.toml` in the directory of a plugin."""

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

PLUGIN_API_VERSION = 1
"""Increased when `bibliograph.plugin_api` or its counterpart in the client changes incompatibly"""

FILE_NAME = "plugin.toml"


class ManifestError(ValueError):
    """The manifest is missing something or contradicts itself."""


class Dependencies(BaseModel):
    """IDs of other plugins."""

    model_config = ConfigDict(extra="forbid")

    required: list[str] = []
    """Have to run, and start earlier"""
    late: list[str] = []
    """Have to run, but may start later, so that two plugins can depend on each other"""
    optional: list[str] = []
    """Start earlier if they are switched on"""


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
    required: bool = False
    """Whether the application does not work without the plugin. It cannot be switched off"""
    enabled: bool = True
    """Whether the plugin runs until an administrator decides otherwise"""
    dependencies: Dependencies = Dependencies()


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
