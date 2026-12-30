"""Archives that exist only for a short time: those that wait for a download, and those that were uploaded."""

import re
import shutil
import time
import uuid
from pathlib import Path

from bibliograph.plugin_api import Conflict, InvalidRequest, NotFound

KEPT_FOR = 24 * 3600
"""Seconds"""
_ID = re.compile(r"[0-9a-f]{32}")


class TemporaryFiles:
    """Archives in a directory, with IDs that nobody can guess."""

    def __init__(self, directory: Path):
        self._directory = directory

    def new(self, group: str = "") -> tuple[str, Path]:
        """ID and path of a new file, which is still missing.

        Args:
            group: Name of a directory for files that belong together. The caller has checked it
        """
        directory = self._directory / group
        directory.mkdir(parents=True, exist_ok=True)
        file_id = uuid.uuid4().hex
        return file_id, directory / f"{file_id}.zip"

    def find(self, file_id: str, group: str = "") -> Path:
        """The path of a file.

        Raises:
            NotFound: If it does not exist any more
        """
        path = self._directory / group / f"{file_id}.zip"
        if not _ID.fullmatch(file_id) or not path.is_file():
            raise NotFound("This file does not exist any more. Please start again")
        return path

    def append(self, file_id: str, offset: int, part: bytes, max_size: int) -> None:
        """Add a part of an upload.

        Args:
            file_id: ID of the file
            offset: Size of the file before
            part: The next bytes
            max_size: How large the file can become
        """
        path = self.find(file_id)
        size = path.stat().st_size
        if size != offset:
            raise Conflict("A part of the upload is missing. Please start again")
        if size + len(part) > max_size:
            path.unlink()
            raise InvalidRequest(
                f"The file is larger than {max_size / 1e9:g} GB. An administrator can allow more in the settings of the plugin"
            )
        with path.open("ab") as file:
            file.write(part)

    def delete_group(self, group: str) -> None:
        """Delete all files that belong together."""
        shutil.rmtree(self._directory / group, ignore_errors=True)

    def delete_old(self) -> None:
        """Delete what nobody has used for a day."""
        for path in self._directory.rglob("*.zip"):
            if path.stat().st_mtime < time.time() - KEPT_FOR:
                path.unlink(missing_ok=True)
