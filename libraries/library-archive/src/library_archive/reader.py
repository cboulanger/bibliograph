"""Reads an archive. Everything in it can be wrong, because it comes from outside."""

import hashlib
import json
import tempfile
import zipfile
import zlib
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from types import TracebackType
from typing import IO, Self

from . import layout
from .errors import ArchiveError
from .model import Folder, Item, Json, Name, folder_from_json, item_from_json, manifest_from_json, name_from_json

MAX_SIZE = 10_000_000_000
MAX_LINE = 100_000_000
"""Bytes of one object, or of one part"""
MAX_ENTRIES = 1_000_000
_PIECE = 1 << 20


class ArchiveReader:
    """Reads an archive piece by piece. Use it as a context manager.

    All methods raise an `ArchiveError` if the archive is damaged, or contains more than it may.
    """

    def __init__(self, path: Path, max_size: int = MAX_SIZE):
        """
        Args:
            path: The archive
            max_size: How many bytes may be unpacked. What the archive says about its size does not count
        """
        self._left = max_size
        with _checked():
            self._zip = zipfile.ZipFile(path)
        try:
            paths = self._zip.namelist()
            if layout.MANIFEST not in paths:
                raise ArchiveError("This is not the archive of a library")
            if len(paths) > MAX_ENTRIES or len(set(paths)) < len(paths):
                raise ArchiveError("The archive is damaged: it has too many files, or two with the same name")
            if any(each.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) for each in self._zip.filelist):
                raise ArchiveError("The archive is compressed in a way that is not supported")
            for each in paths:
                if not layout.is_expected(each):
                    raise ArchiveError(f"The archive contains an unexpected file: {each[:200]}")
            self._paths = frozenset(paths)
            self.manifest = manifest_from_json(self._json(layout.MANIFEST))
        except BaseException:
            self._zip.close()
            raise

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        self._zip.close()

    def folders(self) -> Iterator[Folder]:
        """All folders."""
        return self._lines(layout.FOLDERS, folder_from_json, self.manifest.numbers.folders)

    def names(self) -> Iterator[Name]:
        """What the library itself knows about names."""
        return self._lines(layout.NAMES, name_from_json, self.manifest.numbers.names)

    def items(self) -> Iterator[Item]:
        """All items, notes and attachments."""
        return self._lines(layout.ITEMS, item_from_json, self.manifest.numbers.items)

    @contextmanager
    def open_file(self, item: Item) -> Iterator[Path]:
        """The file of an attachment, which exists only as long as the context."""
        if item.file is None:
            raise ValueError("This item has no file")
        try:
            path = layout.file_path(item.key, item.file)
        except ValueError as error:
            raise ArchiveError(f"The archive is damaged: '{item.key[:100]}' is no key") from error
        digest = hashlib.md5(usedforsecurity=False)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "file"
            with self._open(path) as source, target.open("wb") as copy:
                while piece := self._read(source, _PIECE):
                    digest.update(piece)
                    copy.write(piece)
            if digest.hexdigest() != item.file.md5:
                raise ArchiveError(f"The archive is damaged: the file '{item.file.name}' was changed")
            yield target

    def part(self, name: str) -> Json:
        """What a program has added. The names are in `manifest.parts`."""
        try:
            return self._json(layout.part_path(name))
        except ValueError as error:
            raise ArchiveError("The archive is damaged: a part has a wrong name") from error

    def _json(self, path: str) -> Json:
        with self._open(path) as source:
            content = b"".join(iter(lambda: self._read(source, _PIECE, MAX_LINE), b""))
        return _parse(content)

    def _lines[T](self, path: str, convert: Callable[[Mapping[str, Json]], T], expected: int) -> Iterator[T]:
        number = 0
        with self._open(path) as source:
            while True:
                with _checked():
                    line = source.readline(MAX_LINE + 1)
                if not line:
                    break
                if len(line) > MAX_LINE:
                    raise ArchiveError("The archive contains an object that is too large")
                self._count(len(line))
                data = _parse(line)
                if not isinstance(data, dict):
                    raise ArchiveError(f"The archive is damaged: a line in {path} is no object")
                number += 1
                yield convert(data)
        if number != expected:
            raise ArchiveError(f"The archive is damaged: {path} has {number} lines instead of {expected}")

    @contextmanager
    def _open(self, path: str) -> Iterator[IO[bytes]]:
        if path not in self._paths:
            raise ArchiveError(f"The archive is damaged: {path} is missing")
        with _checked():
            source = self._zip.open(path)
        with source:
            yield source

    def _read(self, source: IO[bytes], size: int, limit: int | None = None) -> bytes:
        with _checked():
            piece = source.read(size)
        self._count(len(piece))
        if limit is not None and source.tell() > limit:
            raise ArchiveError("The archive contains an object that is too large")
        return piece

    def _count(self, size: int) -> None:
        self._left -= size
        if self._left < 0:
            raise ArchiveError("The archive is too large")


def _parse(content: bytes) -> Json:
    try:
        data: Json = json.loads(content)
    except (ValueError, RecursionError) as error:
        raise ArchiveError("The archive is damaged: it contains something that is not JSON") from error
    return data


@contextmanager
def _checked() -> Iterator[None]:
    """Turns the many errors of damaged ZIP files into one."""
    try:
        yield
    except (
        zipfile.BadZipFile,
        zlib.error,
        EOFError,
        NotImplementedError,
        RuntimeError,
        ValueError,
    ) as error:
        raise ArchiveError("This is not a ZIP file, or it is damaged") from error
