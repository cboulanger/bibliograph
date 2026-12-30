"""Writes an archive."""

import hashlib
import json
import tempfile
import zipfile
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import IO, Self

from . import layout
from .model import (
    File,
    Folder,
    Item,
    Json,
    Manifest,
    Name,
    Numbers,
    folder_to_json,
    item_to_json,
    manifest_to_json,
    name_to_json,
)
from .zotero_rdf import write_rdf

README_TEXT = """This file contains a library of Bibliograph, "{name}".

Bibliograph
  An administrator can create the library again from this file, on any server. Do not unpack it for that.

Zotero
  Unpack the file. In Zotero, choose "File", "Import ...", "A file", and then library.rdf, which has to stay beside
  the directory "files". Zotero gives the items new keys and dates, and does not get the trash, saved searches,
  links of names with authority files, and relations other than "related".

Other programs
  items.jsonl has one item, note or attachment in each line, in the form of Zotero's web API. The file of an
  attachment is files/<key>/<filename>.
"""


class ArchiveWriter:
    """Writes an archive piece by piece, so that not everything has to be in memory.

    Use it as a context manager. If something fails in the context, or `finish` was not called, no file is left.
    """

    def __init__(self, path: Path, library_id: str, library_name: str, general_fields: Mapping[str, str] | None = None):
        """
        Args:
            path: File to write
            library_id: ID of the library
            library_name: Its name
            general_fields: The general field for each one that belongs to a single type, as in Zotero's schema, for
                example `publicationTitle` for `bookTitle`. Zotero needs them for the import
        """
        self._path = path
        self._library = (library_id, library_name)
        self._general_fields = general_fields or {}
        self._directory = tempfile.TemporaryDirectory()
        self._lines: dict[str, IO[str]] = {}
        self._numbers = dict.fromkeys((layout.FOLDERS, layout.NAMES, layout.ITEMS), 0)
        self._files = 0
        self._parts: list[str] = []
        self._is_finished = False
        self._zip = zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False)
        for name in self._numbers:
            self._lines[name] = self._temporary(name).open("w", encoding="utf-8", newline="\n")

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        for lines in self._lines.values():
            lines.close()
        self._zip.close()
        self._directory.cleanup()
        if not self._is_finished:
            self._path.unlink(missing_ok=True)

    def add_folder(self, folder: Folder) -> None:
        """Add a folder, in any order."""
        self._add(layout.FOLDERS, folder_to_json(folder))

    def add_name(self, name: Name) -> None:
        """Add what the library itself knows about a name."""
        self._add(layout.NAMES, name_to_json(name))

    def add_item(self, item: Item, source: Path | None = None) -> None:
        """Add an item. Notes and attachments come after the item that they belong to.

        Args:
            item: The item
            source: The content of `item.file`. Its checksum is calculated here
        """
        if (source is None) != (item.file is None):
            raise ValueError("An attachment needs both the file and its description")
        if source is not None and item.file is not None:
            with source.open("rb") as content:
                md5 = hashlib.file_digest(content, lambda: hashlib.md5(usedforsecurity=False)).hexdigest()
            path = layout.file_path(item.key, item.file)
            file = File(path.rpartition("/")[2], item.file.media_type, md5)
            item = replace(item, file=file)
            self._zip.write(source, path)
            self._files += 1
        self._add(layout.ITEMS, item_to_json(item))

    def add_part(self, name: str, data: Json) -> None:
        """Add what only one program understands, under its name."""
        self._zip.writestr(layout.part_path(name), json.dumps(data, ensure_ascii=False))
        self._parts.append(name)

    def finish(self) -> Manifest:
        """Complete the archive."""
        for lines in self._lines.values():
            lines.close()
        rdf = self._temporary(layout.RDF)
        write_rdf(
            rdf, self._temporary(layout.FOLDERS), self._temporary(layout.ITEMS), general_fields=self._general_fields
        )
        for name in (*self._lines, layout.RDF):
            self._zip.write(self._temporary(name), name)
        folders, names, items = self._numbers.values()
        manifest = Manifest(
            *self._library,
            created=datetime.now(UTC).isoformat(timespec="seconds"),
            numbers=Numbers(folders, names, items, self._files),
            parts=self._parts,
        )
        self._zip.writestr(layout.MANIFEST, json.dumps(manifest_to_json(manifest), ensure_ascii=False, indent=2))
        self._zip.writestr(layout.README, README_TEXT.format(name=self._library[1]))
        self._zip.close()
        self._is_finished = True
        return manifest

    def _temporary(self, name: str) -> Path:
        return Path(self._directory.name) / name

    def _add(self, name: str, data: dict[str, Json]) -> None:
        self._lines[name].write(json.dumps(data, ensure_ascii=False) + "\n")
        self._numbers[name] += 1
