"""Copies items and folders from one library to another, which can belong to another system and have other types and fields."""

import asyncio
import hashlib
from collections.abc import Mapping, Sequence
from itertools import batched
from typing import Self

from bibliograph.plugin_api import (
    KEY_LETTERS,
    BibliographError,
    CurrentUser,
    Folder,
    FolderChange,
    InvalidRequest,
    Item,
    ItemChange,
    ItemQuery,
    JobContext,
    LibraryContent,
    LibraryStore,
    NotFound,
    ObjectKind,
    Permission,
    Qualifier,
    Right,
    Statement,
    Status,
    User,
    WriteResult,
    copy_names,
    job,
    post,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field, JsonValue, model_validator

from .convert import convert

BATCH_SIZE = 100
LISTED_PROBLEMS = 50
FILE_NAME = "filename"
SAME_AS = "http://www.w3.org/2002/07/owl#sameAs"
"""Relates a copy and its original, at both. Zotero uses the same predicate, but stores it at one of them"""
CHILD_TYPES = frozenset({"note", "attachment"})
"""They are never related to their copies, also if they belong to no item: Zotero refuses this"""
ATTEMPTS = 3
"""How often to relate an original to its copy while others are changing it"""


class Source(BaseModel):
    """What to copy into the library in the path: either items or a folder."""

    library: str
    items: list[str] = Field(default=[], max_length=20_000)
    source_folder: str | None = None
    """Folder to copy, with those in it and all their items"""
    folder: str | None = None
    """Folder of the target for the copies"""

    @model_validator(mode="after")
    def _check_content(self) -> Self:
        if bool(self.items) == bool(self.source_folder):
            raise ValueError("State either items or a folder")
        return self


class CopyJob(Source):
    """The parameters of the job."""

    target: str
    username: str


class Started(BaseModel):
    """A job that was started. Events tell about its progress."""

    job: str


class Copied(BaseModel):
    """The result of the job."""

    library: str
    copied: int
    """Number of items, without their notes and attachments"""
    folders: int
    """Number of folders"""
    problems: list[str]
    """What was lost, and items that were not copied. A long list is cut off"""
    more_problems: int


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @post("/libraries/{library}/copies", Permission.EDIT)
    async def copy_items(self, library: str, source: Source, user: CurrentUser) -> Started:
        """Copy items or a folder of another library, with notes and attachments, into this one. Each copy and its original are related to each other."""
        if source.library == library:
            raise InvalidRequest("The items are in this library already")
        await asyncio.to_thread(self.context.access.require, user, source.library, Right.VIEW)
        params = CopyJob(**source.model_dump(), target=library, username=user.username)
        started = await self.context.submit_job("copy", params, user)
        return Started(job=started.id)

    @job("copy", resumable=True)
    async def copy(self, context: JobContext, params: CopyJob) -> JsonValue:
        """Copy the items or the folder. After a restart of the server, the job runs again and skips what is there already."""
        result = await asyncio.to_thread(self._copy, context, params)
        return result.model_dump(mode="json")

    def _copy(self, context: JobContext, params: CopyJob) -> Copied:
        # Their rights can have changed if the job runs again
        user = self.context.access.find_user(params.username)
        self.context.access.require(user, params.library, Right.VIEW)
        self.context.access.require(user, params.target, Right.EDIT)
        store = self.context.service(LibraryStore)
        source, target = store.open(params.library, user), store.open(params.target, user)
        # Copying needs no right to change the originals. Then only the copies have the relation
        may_relate = source.schema.statements and source.can_edit() and self._can_edit(user, params.library)
        can_add_files = target.can_add_files()
        problems: list[str] = []
        copied = 0
        levels = _folders_to_copy(source, params.source_folder) if params.source_folder else []
        folders = [folder for level in levels for folder in level]
        _copy_folders(levels, context.job_id, params.folder, target)
        places = _places(folders, context.job_id, params, source)
        for number, keys in enumerate(batched(places, BATCH_SIZE, strict=False)):
            context.report_threadsafe(done=number * BATCH_SIZE, total=len(places))
            items = self.context.private_predicates().hide(source.get(keys))
            children = [key for item in items for key in source.find_keys(ItemQuery(parent=item.key))]
            everything = [*items, *self.context.private_predicates().hide(source.get(children))]
            changes = _changes(
                everything, context.job_id, params, places, source, target, problems, can_add_files=can_add_files
            )
            present = {item.key for item in target.get([change.key for change in changes if change.key])}
            copy_names(everything, source, target)
            files = _files(everything, context.job_id) if can_add_files else {}
            results = target.save([change for change in changes if change.key not in present | files.keys()])
            # Files come after the items that they belong to
            saved = _saved(results) | present
            for change in changes:
                if change.key in files and change.key not in present and (not change.parent or change.parent in saved):
                    results += _copy_file(files[change.key], change, source, target, problems)
            saved |= _saved(results)
            problems += [result.message for result in results if result.status is not Status.SAVED]
            copies = {item.key: key for item in items if (key := _new_key(context.job_id, item.key)) in saved}
            copied += len(copies)
            if may_relate:
                related = {
                    item.key: f"{params.target}/{copies[item.key]}"
                    for item in items
                    if item.key in copies and _gets_relation(item)
                }
                problems += _relate_originals(source, related)
        return Copied(
            library=params.target,
            copied=copied,
            folders=len(folders),
            problems=problems[:LISTED_PROBLEMS],
            more_problems=max(0, len(problems) - LISTED_PROBLEMS),
        )

    def _can_edit(self, user: User, library: str) -> bool:
        return any(each.id == library and each.right >= Right.EDIT for each in self.context.access.libraries(user))


def _saved(results: Sequence[WriteResult[Item]]) -> set[str]:
    return {result.key for result in results if result.status is Status.SAVED}


def _folders_to_copy(source: LibraryContent, key: str) -> list[list[Folder]]:
    """A folder, then the folders in it, then those in these, and so on."""
    below: dict[str | None, list[Folder]] = {}
    folders = source.folders()
    for folder in folders:
        below.setdefault(folder.parent, []).append(folder)
    level = [folder for folder in folders if folder.key == key]
    if not level:
        raise NotFound("This folder does not exist any more")
    levels = []
    seen: set[str] = set()
    while level:
        levels.append(level)
        seen |= {folder.key for folder in level}
        level = [inside for folder in level for inside in below.get(folder.key, []) if inside.key not in seen]
    return levels


def _copy_folders(levels: Sequence[Sequence[Folder]], job_id: str, parent: str | None, target: LibraryContent) -> None:
    """Create the copies of folders.

    Args:
        levels: See `_folders_to_copy`
        job_id: See `_new_key`
        parent: Folder of the target for the first one. None: the top
        target: The other library

    Raises:
        InvalidRequest: If one cannot be created. Its items would have no place then
    """
    if not levels:
        return
    present = {folder.key for folder in target.folders()}
    # Other systems want to know a folder before those in it
    for number, level in enumerate(levels):
        changes = [
            FolderChange(
                key=_new_key(job_id, folder.key),
                name=folder.name,
                parent=_new_key(job_id, folder.parent) if number and folder.parent else parent,
            )
            for folder in level
        ]
        changes = [change for change in changes if change.key not in present]
        names = {change.key: change.name for change in changes}
        for result in target.save_folders(changes) if changes else []:
            if result.status is not Status.SAVED:
                raise InvalidRequest(f"The folder '{names[result.key]}' was not copied. {result.message}")


def _places(folders: Sequence[Folder], job_id: str, params: CopyJob, source: LibraryContent) -> dict[str, list[str]]:
    """The items to copy, with the folders of the target for each. An item in several folders is there once."""
    if not params.source_folder:
        return {key: [params.folder] if params.folder else [] for key in params.items}
    places: dict[str, list[str]] = {}
    for folder in folders:
        for key in source.find_keys(ItemQuery(folder=folder.key)):
            places.setdefault(key, []).append(_new_key(job_id, folder.key))
    return places


def _changes(
    items: list[Item],
    job_id: str,
    params: CopyJob,
    places: Mapping[str, list[str]],
    source: LibraryContent,
    target: LibraryContent,
    problems: list[str],
    *,
    can_add_files: bool,
) -> list[ItemChange]:
    changes = []
    copied = {*places, *(item.key for item in items)}
    for item in items:
        change, lost = convert(item, source.schema, target.schema)
        title = item.fields.get(source.schema.field_for(item.type, "title") or "", "")
        if change is None:
            problems.append(f"{title or item.type}: the library has no type '{item.type}'")
            continue
        if item.fields.get(FILE_NAME):
            lost = [name for name in lost if name != FILE_NAME]  # The file is copied, or reported here
            if not can_add_files:
                problems.append(f"{item.fields[FILE_NAME]}: the file was not copied. The library stores no files")
        if lost:
            problems.append(f"{title or item.type}: the library has no fields for {', '.join(lost)}")
        change.key = _new_key(job_id, item.key)
        if item.parent:
            change.parent = _new_key(job_id, item.parent)
        else:
            change.folders = places.get(item.key, [])
        if target.schema.statements:
            # The copy points to its original only, and not to other copies of it, which do not point back
            kept = [each for each in item.statements if not _is_copy_relation(each)]
            change.statements = [_copy_statement(each, job_id, params, copied) for each in kept]
            if _gets_relation(item):
                change.statements.append(_same_as(f"{params.library}/{item.key}"))
        elif item.statements:
            problems.append(f"{title or item.type}: the library cannot store relations")
        changes.append(change)
    return changes


def _gets_relation(item: Item) -> bool:
    """Whether an item and its copy point to each other."""
    return not item.parent and item.type not in CHILD_TYPES


def _same_as(item: str) -> Statement:
    return Statement(predicate=SAME_AS, kind=ObjectKind.ITEM, object=item)


def _is_copy_relation(statement: Statement) -> bool:
    return statement.predicate == SAME_AS and statement.kind is ObjectKind.ITEM and not statement.subject


def _relate_originals(source: LibraryContent, copies: Mapping[str, str]) -> list[str]:
    """Relate originals to their copies.

    Args:
        source: The library of the originals
        copies: The copies as `library/key`, by the keys of the originals

    Returns:
        What went wrong
    """
    left = dict(copies)
    results: list[WriteResult[Item]] = []
    for _ in range(ATTEMPTS):
        changes = [
            ItemChange(key=item.key, version=item.version, statements=[*item.statements, _same_as(left[item.key])])
            for item in source.get(list(left))
            if not any(_is_copy_relation(each) and each.object == left[item.key] for each in item.statements)
        ]
        try:
            results = source.save(changes) if changes else []
        except BibliographError as error:
            return [f"The originals were not related to their copies. {error}"]
        # Somebody else has changed these in the meantime
        left = {result.key: left[result.key] for result in results if result.status is Status.CONFLICT}
        if not left:
            break
    failed = [result for result in results if result.status is not Status.SAVED]
    return [f"The original was not related to its copy. {result.message}" for result in failed]


def _files(items: list[Item], job_id: str) -> dict[str, Item]:
    """The attachments whose files have to be copied, by the keys of the copies."""
    return {_new_key(job_id, item.key): item for item in items if item.fields.get(FILE_NAME)}


def _copy_file(
    item: Item, change: ItemChange, source: LibraryContent, target: LibraryContent, problems: list[str]
) -> list[WriteResult[Item]]:
    """Copy an attachment with its file. If there is no file, the attachment is copied without it."""
    assert change.key
    try:
        with source.open_file(item.key) as file:
            target.add_file(file.path, file.name, file.media_type, change.parent, change.key)
        change.version = target.get([change.key])[0].version
    except BibliographError as error:
        problems.append(f"{item.fields[FILE_NAME]}: the file was not copied. {error}")
    return target.save([change])


def _copy_statement(statement: Statement, job_id: str, params: CopyJob, copied: set[str]) -> Statement:
    """The statement for the copy. It points to the copies of items that are copied together, and to all others as before."""

    def moved(entry: Qualifier) -> dict[str, str]:
        if entry.kind is not ObjectKind.ITEM:
            return {}
        library, _, key = entry.object.rpartition("/")
        if not library and key in copied:
            return {"object": _new_key(job_id, key)}
        library = library or params.library
        return {"object": key if library == params.target else f"{library}/{key}"}

    qualifiers = [each.model_copy(update=moved(each)) for each in statement.qualifiers]
    # Another statement gets another ID
    return statement.model_copy(update={**moved(statement), "id": "", "qualifiers": qualifiers})


def _new_key(job_id: str, key: str) -> str:
    """The key of a copy. It is always the same within a job, so that the job can be repeated."""
    digest = hashlib.sha256(f"{job_id} {key}".encode()).digest()
    return "".join(KEY_LETTERS[byte % len(KEY_LETTERS)] for byte in digest[:8])
