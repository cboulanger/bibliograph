"""Writes a library into an archive."""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from itertools import batched
from pathlib import Path

from bibliograph.plugin_api import (
    ArchivePart,
    InvalidRequest,
    Item,
    Library,
    LibraryContent,
    LibraryStore,
    NotFound,
    PluginContext,
)
from library_archive import ArchiveWriter, Creator, File, Folder, Name
from library_archive import Item as ArchivedItem

BATCH_SIZE = 200


@dataclass
class ExportReport:
    """What an archive contains, and what it lacks."""

    items: int = 0
    """Without notes and attachments"""
    files: int = 0
    missing_files: list[str] = field(default_factory=list)
    """Names of files that the library knows, but that do not exist"""
    missing_plugins: list[str] = field(default_factory=list)
    """Names of plugins that keep something in the library that is not in the archive"""
    private: int = 0
    """Number of relations that are not in the archive, or not with all details, because they are private"""


def export_library(
    context: PluginContext, library: Library, content: LibraryContent, path: Path, progress: Callable[[int, int], None]
) -> ExportReport:
    """Write an archive.

    Args:
        context: Context of the plugin
        library: The library
        content: Its content
        path: File to write
        progress: Called with the number of objects that are done, and of all. It can raise an error to stop the work
    """
    report = ExportReport()
    general_fields = {name: info.base for name, info in content.schema.fields.items() if info.base}
    with ArchiveWriter(path, library.id, library.name, general_fields) as writer:
        folders = {folder.key: folder for folder in content.folders()}
        for folder in folders.values():
            writer.add_folder(Folder(folder.key, folder.name, folder.parent))
        for entity in content.entities():
            writer.add_name(Name(entity.pid, entity.kind, entity.name, entity.note))
        private = context.private_predicates()
        for item in _in_order(content, progress):
            shown = private.public(item.statements)
            report.private += sum(each not in shown for each in item.statements)
            item.statements = shown
            item.folders = [key for key in item.folders if key in folders]
            _add_item(writer, content, item, report)
        _add_parts(context, library.id, writer, report)
        writer.finish()
    return report


def _in_order(content: LibraryContent, progress: Callable[[int, int], None]) -> Iterator[Item]:
    """All items with those in the trash. Notes and attachments come after the item that they belong to."""
    keys = content.changes(0).items
    children: list[str] = []
    written: set[str] = set()
    done = 0

    def read(wanted: Sequence[str]) -> Iterator[Item]:
        nonlocal done
        for batch in batched(wanted, BATCH_SIZE, strict=False):
            progress(done, len(keys))
            yield from content.get(batch)
            done += len(batch)

    for item in read(keys):
        if item.parent is None:
            written.add(item.key)
            yield item
        else:
            children.append(item.key)
    done -= len(children)
    for item in read(children):
        # Users can go on working, so the item above it can be new, or already deleted
        if item.parent is None or item.parent in written:
            yield item


def _add_item(writer: ArchiveWriter, content: LibraryContent, item: Item, report: ExportReport) -> None:
    archived = ArchivedItem(
        key=item.key,
        type=item.type,
        created=item.created,
        modified=item.modified,
        parent=item.parent,
        fields=item.fields,
        pids=item.pids,
        creators=[Creator(each.role, each.family, each.given, each.pids) for each in item.creators],
        tags=item.tags,
        folders=item.folders,
        statements=[each.model_dump(mode="json", exclude_defaults=True) for each in item.statements],
        trashed=item.trashed,
    )
    report.items += item.type not in ("note", "attachment")
    if item.type == "attachment" and "filename" in item.fields:
        try:
            with content.open_file(item.key) as file:
                values = {**vars(archived), "file": File(file.name, file.media_type)}
                writer.add_item(ArchivedItem(**values), file.path)
                report.files += 1
                return
        except NotFound:
            report.missing_files.append(item.fields["filename"])
    writer.add_item(archived)


def _add_parts(context: PluginContext, library: str, writer: ArchiveWriter, report: ExportReport) -> None:
    """Add what plugins keep in the library, and find those that say nothing about their data."""
    known = {plugin_id for plugin_id, _ in context.providers(LibraryStore)}
    for plugin_id, part in context.providers(ArchivePart):
        known.add(plugin_id)
        data = part.write(library)
        if data is not None:
            writer.add_part(plugin_id, data)
    names = {plugin.id: plugin.name for plugin in context.documentation.plugins()}
    with context.libraries.open(library).read() as connection:
        others = {row[0] for row in connection.execute("SELECT DISTINCT component FROM schema_versions")} - known
        tables = [row[0] for row in connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")]
        for plugin_id in sorted(others):
            # The names of all tables start with the ID of the plugin
            own = [table for table in tables if table.startswith(f"{plugin_id}_")]
            if any(connection.execute(f'SELECT 1 FROM "{table}" LIMIT 1').fetchone() for table in own):
                report.missing_plugins.append(names.get(plugin_id, plugin_id))


def check_exportable(content: LibraryContent) -> None:
    """Refuse libraries that cannot be read as a whole."""
    if not content.can_read_all():
        raise InvalidRequest(
            "This library is only in the other system. It can be exported after an administrator has set up a copy in Bibliograph"
        )
