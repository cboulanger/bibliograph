"""Import and export of files. Other plugins can add formats with the interface `FileFormats`."""

import asyncio
import uuid
from collections import defaultdict
from collections.abc import Sequence
from itertools import batched

from bibliograph.plugin_api import (
    CurrentUser,
    FileContent,
    FileFormat,
    FileFormats,
    FolderChange,
    InvalidRequest,
    ItemQuery,
    JobContext,
    LibraryContent,
    LibraryStore,
    Permission,
    Right,
    Status,
    User,
    get,
    job,
    note_text,
    post,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field, JsonValue

from .bibtex import BibTeX
from .ris import RIS
from .table import Table

BATCH_SIZE = 200
LISTED_PROBLEMS = 100
MAX_FILE_SIZE = 50_000_000
"""Letters"""


class FormatInfo(BaseModel):
    """A format of files."""

    id: str
    label: str
    extensions: list[str]
    can_read: bool
    """Whether files can be imported"""
    plugin: str
    """ID of the plugin that has added the format"""


class File(BaseModel):
    """A file to import."""

    name: str = Field(max_length=255)
    text: str = Field(max_length=MAX_FILE_SIZE, repr=False)
    format: str | None = None
    """ID of the format. Null: the one that fits"""
    folder: str | None = None
    """Folder for the items, or for the new folder"""
    new_folder: str | None = Field(default=None, max_length=255)
    """Name of a folder that is created for the items"""


class ImportJob(BaseModel):
    """The parameters of the job. The content is not among them, because the job queue would store it."""

    library: str
    username: str
    content: str
    folder: str | None
    new_folder: str | None


class Started(BaseModel):
    """A job that was started. Events tell about its progress."""

    job: str
    found: int
    """Number of items in the file"""


class Imported(BaseModel):
    """The result of the job."""

    library: str
    imported: int
    folder: str | None
    """Folder with the new items"""
    problems: list[str]
    """What could not be read or stored. A long list is cut off"""
    more_problems: int


class Export(BaseModel):
    """What to export."""

    format: str
    items: list[str] | None = Field(default=None, max_length=100_000)
    """Keys of the items. Null: all that fit the query"""
    query: ItemQuery = ItemQuery()


class ExportedFile(BaseModel):
    """A file for the user."""

    name: str
    media_type: str
    text: str
    total: int
    """Number of items"""


class OwnFormats(FileFormats):
    """The formats of this plugin."""

    def formats(self) -> Sequence[FileFormat]:
        """All of them."""
        return (BibTeX(), RIS(), Table())


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @provides(FileFormats)
    def own_formats(self) -> FileFormats:
        """They are used like those of other plugins."""
        self._waiting: dict[str, FileContent] = {}
        return OwnFormats()

    def _providers(self, user: User) -> list[tuple[str, FileFormats]]:
        """The plugins with formats for this user."""
        return [each for each in self.context.providers(FileFormats) if self.context.works_for(user, each[0])]

    def _formats(self, user: User) -> dict[str, FileFormat]:
        return {each.id: each for _, provider in self._providers(user) for each in provider.formats()}

    @get("/formats", Permission.VISIT)
    def list_formats(self, user: CurrentUser) -> list[FormatInfo]:
        """All formats."""
        return [
            FormatInfo(
                id=each.id, label=each.label, extensions=list(each.extensions), can_read=each.can_read, plugin=plugin_id
            )
            for plugin_id, provider in self._providers(user)
            for each in provider.formats()
        ]

    @post("/libraries/{library}/imports", Permission.EDIT)
    async def import_file(self, library: str, file: File, user: CurrentUser) -> Started:
        """Read a file and add its items to the library."""
        content = await asyncio.to_thread(self._read, library, file, user)
        if not content.items:
            reason = f" {content.problems[0]}" if content.problems else ""
            raise InvalidRequest(f"There are no items in this file.{reason}")
        params = ImportJob(
            library=library,
            username=user.username,
            content=uuid.uuid4().hex,
            folder=file.folder,
            new_folder=(file.new_folder or "").strip() or None,
        )
        self._waiting[params.content] = content
        started = await self.context.submit_job("import", params, user)
        return Started(job=started.id, found=sum(item.parent is None for item in content.items))

    @post("/libraries/{library}/exports", Permission.VISIT)
    def export_items(self, library: str, export: Export, user: CurrentUser) -> ExportedFile:
        """Write items with their notes into a file. Attachments are left out."""
        used = self._formats(user).get(export.format)
        if used is None:
            raise InvalidRequest(f"There is no format '{export.format}'")
        content = self.context.service(LibraryStore).open(library, user)
        keys = export.items if export.items is not None else content.find_keys(export.query)
        items = [
            item for batch in batched(keys, 1000, strict=False) for item in content.get(batch) if item.parent is None
        ]
        notes = defaultdict(list)
        for batch in batched((item.key for item in items), 1000, strict=False):
            for child in content.children(batch):
                if child.parent and (text := note_text(child.fields.get("note", ""))):
                    notes[child.parent].append(text)
        return ExportedFile(
            name=f"{library}{used.extensions[0]}",
            media_type=used.media_type,
            text=used.write(self.context.private_predicates().hide(items), content.schema, notes, library),
            total=len(items),
        )

    def _read(self, library: str, file: File, user: User) -> FileContent:
        content = self._open(library, user.username, Right.EDIT)
        if not content.can_edit():
            raise InvalidRequest("You cannot change this library")
        return self._format_of(file, user).read(file.text, content.schema)

    def _format_of(self, file: File, user: User) -> FileFormat:
        formats = {key: each for key, each in self._formats(user).items() if each.can_read}
        if file.format is not None:
            if file.format not in formats:
                raise InvalidRequest(f"There is no format '{file.format}'")
            return formats[file.format]
        name = file.name.lower()
        for each in formats.values():
            if name.endswith(each.extensions):
                return each
        for each in formats.values():
            if each.recognizes(file.text):
                return each
        raise InvalidRequest("The format of this file is unknown")

    def _open(self, library: str, username: str, right: Right) -> LibraryContent:
        user = self.context.access.find_user(username)
        self.context.access.require(user, library, right)
        return self.context.service(LibraryStore).open(library, user)

    @job("import")
    async def store_items(self, context: JobContext, params: ImportJob) -> JsonValue:
        """Store the items that were read."""
        content = self._waiting.pop(params.content, None)
        if content is None:
            raise InvalidRequest("The server was restarted. Please import the file again")
        result = await asyncio.to_thread(self._store, context, params, content)
        return result.model_dump(mode="json")

    def _store(self, context: JobContext, params: ImportJob, file: FileContent) -> Imported:
        library = self._open(params.library, params.username, Right.EDIT)
        folder = params.folder
        problems = list(file.problems)
        if params.new_folder:
            [created] = library.save_folders([FolderChange(name=params.new_folder, parent=folder)])
            if created.status is not Status.SAVED:
                raise InvalidRequest(created.message)
            folder = created.key
        imported = 0
        for number, batch in enumerate(batched(file.items, BATCH_SIZE, strict=False)):
            context.report_threadsafe(done=number * BATCH_SIZE, total=len(file.items))
            for change in batch:
                if folder and change.parent is None:
                    change.folders = [folder]
            for change, result in zip(batch, library.save(batch), strict=True):
                if result.status is Status.SAVED:
                    imported += change.parent is None
                else:
                    title = next(
                        (change.fields[name] for name in ("title", "citationKey") if name in change.fields), ""
                    )
                    problems.append(f"{title or change.type}: {result.message}")
        return Imported(
            library=params.library,
            imported=imported,
            folder=folder,
            problems=problems[:LISTED_PROBLEMS],
            more_problems=max(0, len(problems) - LISTED_PROBLEMS),
        )
