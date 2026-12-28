"""Python packages that plugins need. The manifest names them, and the environment of the server has to provide them."""

import importlib.metadata
from dataclasses import dataclass

from packaging.requirements import Requirement


@dataclass(frozen=True)
class PythonPackage:
    """A package that a plugin needs, compared with what is installed."""

    requirement: str
    """As in the manifest, for example `pypdf>=6.0.0`"""
    installed: str | None
    """The installed version, None if the package is missing"""
    is_met: bool


def check_packages(requirements: list[str]) -> list[PythonPackage]:
    """Compare requirements with the environment. Those that do not apply here, because of a marker, are left out.

    Args:
        requirements: As in the manifest, which has checked their form. Optional parts of a package, such as `[s3]`, are not
            examined
    """
    return [_check(each) for each in map(Requirement, requirements) if each.marker is None or each.marker.evaluate()]


def _check(requirement: Requirement) -> PythonPackage:
    try:
        installed = importlib.metadata.version(requirement.name)
    except importlib.metadata.PackageNotFoundError:
        return PythonPackage(str(requirement), None, False)
    return PythonPackage(str(requirement), installed, requirement.specifier.contains(installed, prereleases=True))


def describe_unmet(packages: list[PythonPackage]) -> str:
    """What is missing, for administrators. Empty if everything is there."""
    return ", ".join(
        f"{package.requirement} ({f'installed: {package.installed}' if package.installed else 'not installed'})"
        for package in packages
        if not package.is_met
    )
