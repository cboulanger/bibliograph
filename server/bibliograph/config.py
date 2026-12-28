"""Settings from the environment. Everything that administrators change at runtime is in the database instead."""

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).parents[2]


@dataclass(frozen=True)
class Settings:
    """Where the application finds its files, and the few secrets it needs to start."""

    data_dir: Path = ROOT / "data"
    """Databases, and the encryption key if `secrets_key` is empty. Has to be on a local disk."""
    client_dir: Path = ROOT / "client" / "compiled" / "build"
    """Output directory of the qooxdoo compiler, served at `/`"""
    plugin_dirs: tuple[Path, ...] = (ROOT / "plugins",)
    """Directories that contain one directory per plugin"""
    docs_dir: Path = ROOT / "docs"
    """The documentation of this version. The image contains only what users and administrators read"""
    package_file: Path = ROOT / "package.json"
    """Contains the number of the version"""
    commit: str = ""
    """Hash of the commit from which the image was built"""
    commit_date: str = ""
    """Date of this commit"""
    enabled_plugins: frozenset[str] = frozenset()
    """Optional plugins that are switched on although their manifest leaves them off, until an administrator decides"""
    secrets_key: str = field(default="", repr=False)
    """Fernet key that encrypts the stored secrets"""
    secrets_key_file: Path | None = None
    """File with this key, if `secrets_key` is empty. It is created if it does not exist. None: in `data_dir`"""
    admin_password: str = field(default="", repr=False)
    """Password of the user `admin`, who is created if there are no users yet"""
    secure_cookies: bool = False
    """Whether browsers may send the session cookie through HTTPS only"""

    @classmethod
    def from_environment(cls) -> "Settings":
        """Read the variables `BIBLIOGRAPH_*`; an unset or empty one keeps the default."""

        def get(name: str, default: str) -> str:
            return os.environ.get(f"BIBLIOGRAPH_{name}") or default

        key_file = get("SECRETS_KEY_FILE", "")
        plugin_dirs = get("PLUGIN_DIRS", str(ROOT / "plugins"))
        return cls(
            data_dir=Path(get("DATA_DIR", str(cls.data_dir))),
            client_dir=Path(get("CLIENT_DIR", str(cls.client_dir))),
            plugin_dirs=tuple(Path(entry) for entry in plugin_dirs.split(os.pathsep)),
            commit=get("COMMIT", ""),
            commit_date=get("COMMIT_DATE", ""),
            enabled_plugins=frozenset(name.strip() for name in get("ENABLED_PLUGINS", "").split(",") if name.strip()),
            secrets_key=get("SECRETS_KEY", ""),
            secrets_key_file=Path(key_file) if key_file else None,
            admin_password=get("ADMIN_PASSWORD", ""),
            secure_cookies=get("SECURE_COOKIES", "0").lower() in ("1", "true", "yes"),
        )
