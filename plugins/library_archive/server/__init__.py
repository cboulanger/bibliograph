"""Exports a library with everything in it as one file, and creates a library from such a file."""

import asyncio
import threading
from dataclasses import asdict
from typing import Annotated

from bibliograph.plugin_api import (
    BibliographError,
    Conflict,
    CurrentUser,
    Forbidden,
    InvalidRequest,
    JobContext,
    LibrariesChanged,
    LibraryDeleted,
    LibraryStore,
    Permission,
    PluginSettings,
    Right,
    SettingField,
    User,
    delete,
    get,
    job,
    on,
    on_start,
    post,
    provides,
    put,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from fastapi import Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from library_archive import ArchiveError, ArchiveReader
from pydantic import BaseModel, Field, JsonValue

from .exporting import check_exportable, export_library
from .files import TemporaryFiles
from .importing import import_library

MAX_PART = 64_000_000
"""Bytes of one request. Archives are uploaded in parts, because servers in front of the application limit requests"""
CLEAN_UP_INTERVAL = 3600.0
"""Seconds"""
LISTED = 20
"""Names of missing files that are shown"""
UNFINISHED = "unfinished"
"""Setting with the IDs of the libraries that are being created"""

FIELDS = [
    SettingField(
        id="max_size",
        labels={"en": "Largest archive (GB)", "de": "Größtes Archiv (GB)"},
        kind="number",
        default=10,
        minimum=1,
        maximum=1000,
        help={
            "en": "Limits the size of a file that is imported, and also what it contains after unpacking.",
            "de": "Begrenzt die Größe einer Datei beim Import, und auch die Größe ihres Inhalts nach dem Entpacken.",
        },
    )
]


class ExportJob(BaseModel):
    """The parameters of an export."""

    library: str
    username: str


class ExportedLibrary(BaseModel):
    """The result of an export."""

    file: str
    """ID for `download`"""
    items: int
    files: int
    missing_files: list[str]
    """Files that are not in the storage any more. A long list is cut off"""
    more_missing_files: int
    missing_plugins: list[str]
    """Names of plugins whose data are not in the archive"""
    private: int
    """Number of relations that were left out, at least in part, because they are private"""


class Started(BaseModel):
    """A job that was started. Events tell about its progress."""

    job: str


class NewUpload(BaseModel):
    """A file that will be uploaded."""

    id: str


class ProjectChoice(BaseModel):
    """A project for the new library."""

    id: str
    name: str


class UploadedArchive(BaseModel):
    """What administrators want to know before they import an archive."""

    library_id: str
    """Proposal for the ID of the new library, which no other one has"""
    library_name: str
    created: str
    items: int
    """With notes and attachments"""
    files: int
    projects: list[ProjectChoice]


class NewLibrary(BaseModel):
    """How to create a library from an archive."""

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")
    name: str = Field(min_length=1, max_length=200)
    project: str | None = None
    """ID of a project. Null: none, so that nobody can open the library yet"""


class ImportJob(NewLibrary):
    """The parameters of an import."""

    upload: str
    username: str


class ImportedLibrary(BaseModel):
    """The result of an import."""

    library: str
    items: int
    adapted: int
    """Items with fields that this version does not know. They are in the field `extra`"""
    missing_plugins: list[str]
    """Plugins whose data are in the archive, but that do not run here"""


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @provides(PluginSettings)
    def plugin_settings(self) -> PluginSettings:
        """How large archives can be."""
        self._settings = PluginSettings(self.context.plugin_id, self.context.settings, FIELDS)
        return self._settings

    @on_start
    def start(self) -> None:
        """Remove what is left from before, and start the thread that deletes old files."""
        self._exports = TemporaryFiles(self.context.directory / "exports")
        self._uploads = TemporaryFiles(self.context.directory / "uploads")
        self._lock = threading.Lock()
        for library in self._unfinished():
            # The server was stopped during an import
            self._discard(library)
        self._stopped = threading.Event()
        thread = threading.Thread(target=self._clean_up, name="library_archive", daemon=True)
        self.context.on_stop(lambda: thread.join(timeout=10))
        self.context.on_stop(self._stopped.set)
        thread.start()

    def _clean_up(self) -> None:
        while not self._stopped.is_set():
            try:
                self._exports.delete_old()
                self._uploads.delete_old()
            except OSError:
                self.context.logger.exception("Old archives cannot be deleted")
            self._stopped.wait(CLEAN_UP_INTERVAL)

    @on(LibraryDeleted)
    def delete_exports(self, event: LibraryDeleted) -> None:
        """Another library can get the same ID, but its managers must not get the content of this one."""
        self._exports.delete_group(event.library)

    # Export

    @post("/libraries/{library}/exports", Permission.MANAGE)
    async def start_export(self, library: str, user: CurrentUser) -> Started:
        """Write a library into an archive. The archive contains private notes and the trash."""
        content = await run_in_threadpool(self.context.service(LibraryStore).open, library, user)
        check_exportable(content)
        started = await self.context.submit_job("export", ExportJob(library=library, username=user.username), user)
        return Started(job=started.id)

    @get("/libraries/{library}/exports/{file}", Permission.MANAGE)
    def download(self, library: str, file: str) -> FileResponse:
        """An archive that an export has written."""
        path = self._exports.find(file, library)
        return FileResponse(path, media_type="application/zip", filename=f"{library}.bibliograph.zip")

    @job("export", max_concurrent=2)
    async def export(self, context: JobContext, params: ExportJob) -> JsonValue:
        """Write the archive."""
        result = await asyncio.to_thread(self._export, context, params)
        return result.model_dump(mode="json")

    def _export(self, context: JobContext, params: ExportJob) -> ExportedLibrary:
        user = self.context.access.find_user(params.username)
        self.context.access.require(user, params.library, Right.MANAGE)
        library = self.context.libraries.get(params.library)
        content = self.context.service(LibraryStore).open(params.library, user)
        file_id, path = self._exports.new(params.library)
        report = export_library(
            self.context, library, content, path, lambda done, total: context.report_threadsafe(done=done, total=total)
        )
        return ExportedLibrary(
            file=file_id,
            items=report.items,
            files=report.files,
            missing_files=report.missing_files[:LISTED],
            more_missing_files=max(0, len(report.missing_files) - LISTED),
            missing_plugins=report.missing_plugins,
            private=report.private,
        )

    # Import

    @post("/uploads", Permission.ADMIN)
    def start_upload(self) -> NewUpload:
        """Announce an archive, which is then sent in parts."""
        upload, path = self._uploads.new()
        path.touch()
        return NewUpload(id=upload)

    @put("/uploads/{upload}", Permission.ADMIN, status_code=204)
    async def upload_part(self, upload: str, offset: Annotated[int, Query(ge=0)], request: Request) -> None:
        """Send the next part of an archive. The body is the content, and `offset` the size of what was sent before."""
        part = bytearray()
        async for piece in request.stream():
            part += piece
            if len(part) > MAX_PART:
                raise InvalidRequest(f"A part can have at most {MAX_PART // 1_000_000} MB")
        await run_in_threadpool(self._uploads.append, upload, offset, bytes(part), self._max_size)

    @get("/uploads/{upload}", Permission.ADMIN)
    def describe_upload(self, upload: str) -> UploadedArchive:
        """What an archive says about itself, with proposals for the import."""
        try:
            with ArchiveReader(self._uploads.find(upload), self._max_size) as archive:
                manifest = archive.manifest
        except ArchiveError as error:
            raise InvalidRequest(str(error)) from error
        libraries = self.context.libraries.list()
        return UploadedArchive(
            library_id=_unused(manifest.library_id, {each.id for each in libraries}, "-{}"),
            library_name=_unused(manifest.library_name, {each.name for each in libraries}, " ({})"),
            created=manifest.created,
            items=manifest.numbers.items,
            files=manifest.numbers.files,
            projects=[ProjectChoice(id=each.id, name=each.name) for each in self.context.access.projects()],
        )

    @delete("/uploads/{upload}", Permission.ADMIN, status_code=204)
    def delete_upload(self, upload: str) -> None:
        """Forget an archive that is not imported."""
        self._uploads.find(upload).unlink(missing_ok=True)

    @post("/uploads/{upload}/import", Permission.ADMIN)
    async def start_import(self, upload: str, new: NewLibrary, user: CurrentUser) -> Started:
        """Create a library from an archive."""
        await run_in_threadpool(self._check, upload, new)
        params = ImportJob(**new.model_dump(), upload=upload, username=user.username)
        started = await self.context.submit_job("import", params, user)
        return Started(job=started.id)

    def _check(self, upload: str, new: NewLibrary) -> None:
        """Find now what would let the job fail, so that the user can choose something else."""
        self._uploads.find(upload)
        if new.id in {each.id for each in self.context.libraries.list()}:
            raise Conflict("There is already a library with this ID")
        if new.project and new.project not in {each.id for each in self.context.access.projects()}:
            raise InvalidRequest("There is no such project")

    @job("import", max_concurrent=1)
    async def create_library(self, context: JobContext, params: ImportJob) -> JsonValue:
        """Create the library."""
        result = await asyncio.to_thread(self._import, context, params)
        return result.model_dump(mode="json")

    def _import(self, context: JobContext, params: ImportJob) -> ImportedLibrary:
        user = self.context.access.find_user(params.username)
        self._require_admin(user)
        path = self._uploads.find(params.upload)
        self.context.libraries.add(params.id, params.name)
        self._remember(params.id, is_unfinished=True)
        try:
            with ArchiveReader(path, self._max_size) as archive:
                report = import_library(
                    self.context,
                    params.id,
                    archive,
                    lambda done, total: context.report_threadsafe(done=done, total=total),
                    user,
                )
            if params.project:
                self.context.access.set_library(params.project, params.id)
        except BaseException as error:
            self._discard(params.id)
            if isinstance(error, ArchiveError):
                raise InvalidRequest(str(error)) from error
            raise
        self._remember(params.id, is_unfinished=False)
        path.unlink(missing_ok=True)
        self.context.emit(LibrariesChanged())
        return ImportedLibrary(library=params.id, **asdict(report))

    @staticmethod
    def _require_admin(user: User) -> None:
        if not user.is_admin:
            raise Forbidden("Only administrators can create libraries")

    @property
    def _max_size(self) -> int:
        return self._settings.number("max_size") * 1_000_000_000

    def _discard(self, library: str) -> None:
        """Delete a library whose import has failed."""
        try:
            self.context.libraries.delete(library)
        except BibliographError:
            self.context.logger.exception("The unfinished library '%s' cannot be deleted", library)
        self._remember(library, is_unfinished=False)
        self.context.emit(LibrariesChanged())

    def _unfinished(self) -> list[str]:
        found = self.context.settings.get(UNFINISHED)
        return [each for each in found if isinstance(each, str)] if isinstance(found, list) else []

    def _remember(self, library: str, *, is_unfinished: bool) -> None:
        with self._lock:
            others: list[JsonValue] = [each for each in self._unfinished() if each != library]
            self.context.settings.set(UNFINISHED, [*others, library] if is_unfinished else others)


def _unused(text: str, used: set[str], pattern: str) -> str:
    """The text, with a number if it is used already."""
    number, found = 1, text
    while found in used:
        number += 1
        found = f"{text}{pattern.format(number)}"
    return found
