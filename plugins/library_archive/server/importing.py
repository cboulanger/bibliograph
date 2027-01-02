"""Creates a library from an archive."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field

from bibliograph.plugin_api import (
    ArchivePart,
    Entity,
    Folder,
    InvalidRequest,
    ItemChange,
    ItemFile,
    LibraryStore,
    OriginalItem,
    PluginContext,
    Schema,
    User,
    adapt,
)
from library_archive import ArchiveReader, File, Item
from pydantic import ValidationError

REPORT_EVERY = 50


@dataclass
class ImportReport:
    """What was imported, and what was not."""

    items: int = 0
    """Without notes and attachments"""
    adapted: int = 0
    """Items with fields that this version does not know. They are in the field `extra`"""
    missing_plugins: list[str] = field(default_factory=list)
    """IDs of the plugins whose data are in the archive, but that do not run here"""


def import_library(
    context: PluginContext, library: str, archive: ArchiveReader, progress: Callable[[int, int], None], user: User
) -> ImportReport:
    """Write the content of an archive into a new library.

    Args:
        context: Context of the plugin
        library: ID of the library, which is empty. If this fails, the caller has to delete it
        archive: The archive
        progress: Called with the number of items that are done, and of all. It can raise an error to stop the work
        user: Who counts as the creator of the items, because the archive does not tell who has created them

    Raises:
        InvalidRequest: If something in the archive does not make sense
        ArchiveError: If it is damaged
    """
    report = ImportReport()
    store = context.service(LibraryStore)
    try:
        folders = [Folder(key=each.key, version=0, name=each.name, parent=each.parent) for each in archive.folders()]
        entities = [Entity.model_validate(vars(name)) for name in archive.names()]
    except ValidationError as error:
        raise InvalidRequest(f"The archive contains a wrong name: {_message(error)}") from error
    store.fill(library, folders, _items(archive, store.schema, report, progress), entities, user)
    parts = dict(context.providers(ArchivePart))
    for name in archive.manifest.parts:
        if name in parts:
            parts[name].read(library, archive.part(name))
        else:
            report.missing_plugins.append(name)
    return report


def _items(
    archive: ArchiveReader, schema: Schema, report: ImportReport, progress: Callable[[int, int], None]
) -> Iterator[OriginalItem]:
    total = archive.manifest.numbers.items
    for number, item in enumerate(archive.items()):
        if number % REPORT_EVERY == 0 or item.file:
            progress(number, total)
        try:
            content = ItemChange.model_validate(
                {
                    "key": item.key,
                    "type": item.type,
                    "parent": item.parent,
                    "fields": item.fields,
                    "pids": item.pids,
                    "creators": [vars(creator) for creator in item.creators],
                    "tags": item.tags,
                    "folders": item.folders,
                    "statements": item.statements,
                    "trashed": item.trashed,
                }
            )
        except ValidationError as error:
            raise InvalidRequest(
                f"The archive contains a wrong item, {item.fields.get('title', '')[:100]} ({item.key[:100]}): {_message(error)}"
            ) from error
        report.items += item.type not in ("note", "attachment")
        opener = _opener(archive, item, item.file) if item.file else None
        yield OriginalItem(_adapted(content, schema, report), item.created, item.modified, opener)


def _adapted(item: ItemChange, schema: Schema, report: ImportReport) -> ItemChange:
    """The item with those types of fields and roles that this version knows."""
    info = schema.types.get(item.type or "")
    if info is None:
        return item  # The store refuses it with a message
    known = {*info.fields, "filename"} if item.type == "attachment" else set(info.fields)
    if item.fields.keys() <= known and {creator.role for creator in item.creators or []} <= set(info.creators):
        return item
    new = adapt(item, schema)
    assert new
    report.adapted += 1
    return item.model_copy(update={"fields": new.fields, "pids": new.pids, "creators": new.creators})


def _opener(archive: ArchiveReader, item: Item, file: File) -> Callable[[], AbstractContextManager[ItemFile]]:
    @contextmanager
    def open_file() -> Iterator[ItemFile]:
        with archive.open_file(item) as path:
            yield ItemFile(path, file.name, file.media_type or "application/octet-stream")

    return open_file


def _message(error: ValidationError) -> str:
    first = error.errors()[0]
    return f"{'.'.join(str(each) for each in first['loc'])}: {first['msg']}"
