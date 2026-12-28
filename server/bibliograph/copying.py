"""Writes the data directory as an archive while the server is running, and reads it back."""

import sqlite3
import tarfile
import tempfile
from pathlib import Path
from typing import BinaryIO

from bibliograph.errors import Conflict, InvalidRequest

HEADER = b"SQLite format 3\x00"
BESIDE = ("-wal", "-shm", "-journal")
"""Endings of the files that SQLite keeps beside a database. Its copy does not need them"""


def write_archive(data_dir: Path, target: BinaryIO) -> None:
    """Write all files as a tar archive.

    SQLite copies the databases, so each of them is complete in itself, also while somebody is writing. They come first:
    a file that a database mentions is written before the entry, so it is found afterwards.
    """
    files = [file for file in sorted(data_dir.rglob("*")) if file.is_file()]
    databases = [file for file in files if _is_database(file)]
    left_out = {*databases, *(Path(f"{file}{ending}") for file in databases for ending in BESIDE)}
    with tarfile.open(fileobj=target, mode="w|") as archive, tempfile.TemporaryDirectory() as temporary:
        for file in databases:
            copy = Path(temporary) / "copy.db"
            if _copy_database(file, copy):
                archive.add(copy, file.relative_to(data_dir))
            copy.unlink(missing_ok=True)
        for file in files:
            if file not in left_out:
                try:
                    archive.add(file, file.relative_to(data_dir))
                except FileNotFoundError:
                    continue  # Deleted in the meantime


def read_archive(source: BinaryIO, data_dir: Path) -> None:
    """Unpack an archive into an empty data directory.

    Raises:
        Conflict: If the directory contains something already
        InvalidRequest: If the archive cannot be read. A part of it may be there then
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    if any(data_dir.iterdir()):
        raise Conflict(f"The directory {data_dir} is not empty")
    try:
        with tarfile.open(fileobj=source, mode="r|") as archive:
            archive.extractall(data_dir, filter="data")
    except tarfile.TarError as error:
        raise InvalidRequest(
            f"The archive is damaged or incomplete: {error}. Empty the directory {data_dir} before you try again"
        ) from error


def _is_database(file: Path) -> bool:
    try:
        with file.open("rb") as content:
            return content.read(len(HEADER)) == HEADER
    except FileNotFoundError:
        return False


def _copy_database(file: Path, target: Path) -> bool:
    """Copy a database, and return whether it was still there."""
    if not file.exists():
        return False
    source = sqlite3.connect(f"{file.absolute().as_uri()}?mode=ro", uri=True, timeout=30)
    copy = sqlite3.connect(target)
    try:
        source.backup(copy)
    finally:
        copy.close()
        source.close()
    return True
