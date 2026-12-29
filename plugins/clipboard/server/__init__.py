"""Copies items from one library to another, which can belong to another system and have other types and fields."""

import asyncio
import hashlib
from collections.abc import Mapping
from itertools import batched

from bibliograph.plugin_api import (
    KEY_LETTERS,
    BibliographError,
    CurrentUser,
    InvalidRequest,
    Item,
    ItemChange,
    ItemQuery,
    JobContext,
    LibraryContent,
    LibraryStore,
    ObjectKind,
    Permission,
    Qualifier,
    Right,
    Statement,
    Status,
    User,
    WriteResult,
    job,
    post,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field, JsonValue

from .convert import convert

BATCH_SIZE = 100
LISTED_PROBLEMS = 50
FILE_NAME = "filename"
SAME_AS = "http://www.w3.org/2002/07/owl#sameAs"
"""Relates a copy and its original, at both. Zotero uses the same predicate, but stores it at one of them"""
ATTEMPTS = 3
"""How often to relate an original to its copy while others are changing it"""


class Source(BaseModel):
    """What to copy into the library in the path."""

    library: str
    items: list[str] = Field(min_length=1, max_length=20_000)
    folder: str | None = None
    """Folder of the target for the copies"""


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
    problems: list[str]
    """What was lost, and items that were not copied. A long list is cut off"""
    more_problems: int


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @post("/libraries/{library}/copies", Permission.EDIT)
    async def copy_items(self, library: str, source: Source, user: CurrentUser) -> Started:
        """Copy items of another library, with their notes and attachments, into this one. Each copy and its original are related to each other."""
        if source.library == library:
            raise InvalidRequest("The items are in this library already")
        await asyncio.to_thread(self.context.access.require, user, source.library, Right.VIEW)
        params = CopyJob(**source.model_dump(), target=library, username=user.username)
        started = await self.context.submit_job("copy", params, user)
        return Started(job=started.id)

    @job("copy", resumable=True)
    async def copy(self, context: JobContext, params: CopyJob) -> JsonValue:
        """Copy the items. After a restart of the server, the job runs again and skips what is there already."""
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
        problems: list[str] = []
        copied = 0
        for number, keys in enumerate(batched(params.items, BATCH_SIZE, strict=False)):
            context.report_threadsafe(done=number * BATCH_SIZE, total=len(params.items))
            items = source.get(keys)
            children = [key for item in items for key in source.find_keys(ItemQuery(parent=item.key))]
            everything = [*items, *source.get(children)]
            changes = _changes(everything, context.job_id, params, source, target, problems)
            present = {item.key for item in target.get([change.key for change in changes if change.key])}
            _copy_names(everything, source, target)
            files = _files(everything, context.job_id, target)
            results = target.save([change for change in changes if change.key not in present | files.keys()])
            saved = {result.key for result in results if result.status is Status.SAVED} | present
            for change in changes:
                if change.key in files and change.key not in present and change.parent in saved:
                    results += _copy_file(files[change.key], change, source, target, problems)
            problems += [result.message for result in results if result.status is not Status.SAVED]
            copies = {item.key: key for item in items if (key := _new_key(context.job_id, item.key)) in saved}
            copied += len(copies)
            if may_relate:
                related = {
                    item.key: f"{params.target}/{copies[item.key]}"
                    for item in items
                    if item.key in copies and not item.parent
                }
                problems += _relate_originals(source, related)
        return Copied(
            library=params.target,
            copied=copied,
            problems=problems[:LISTED_PROBLEMS],
            more_problems=max(0, len(problems) - LISTED_PROBLEMS),
        )

    def _can_edit(self, user: User, library: str) -> bool:
        return any(each.id == library and each.right >= Right.EDIT for each in self.context.access.libraries(user))


def _changes(
    items: list[Item],
    job_id: str,
    params: CopyJob,
    source: LibraryContent,
    target: LibraryContent,
    problems: list[str],
) -> list[ItemChange]:
    changes = []
    copied = {*params.items, *(item.key for item in items)}
    for item in items:
        change, lost = convert(item, source.schema, target.schema)
        title = item.fields.get(source.schema.field_for(item.type, "title") or "", "")
        if change is None:
            problems.append(f"{title or item.type}: the library has no type '{item.type}'")
            continue
        if item.parent and target.can_add_files() and FILE_NAME in lost:
            lost.remove(FILE_NAME)  # The file is copied
        if lost:
            problems.append(f"{title or item.type}: the library has no fields for {', '.join(lost)}")
        change.key = _new_key(job_id, item.key)
        if item.parent:
            change.parent = _new_key(job_id, item.parent)
        elif params.folder:
            change.folders = [params.folder]
        if target.schema.statements:
            # The copy points to its original only, and not to other copies of it, which do not point back
            kept = [each for each in item.statements if not _is_copy_relation(each)]
            change.statements = [_copy_statement(each, job_id, params, copied) for each in kept]
            if not item.parent:
                change.statements.append(_same_as(f"{params.library}/{item.key}"))
        elif item.statements:
            problems.append(f"{title or item.type}: the library cannot store relations")
        changes.append(change)
    return changes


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


def _files(items: list[Item], job_id: str, target: LibraryContent) -> dict[str, Item]:
    """The attachments whose files have to be copied, by the keys of the copies. A file always belongs to an item."""
    if not target.can_add_files():
        return {}
    return {_new_key(job_id, item.key): item for item in items if item.parent and item.fields.get(FILE_NAME)}


def _copy_file(
    item: Item, change: ItemChange, source: LibraryContent, target: LibraryContent, problems: list[str]
) -> list[WriteResult[Item]]:
    """Copy an attachment with its file. If there is no file, the attachment is copied without it."""
    assert change.key and change.parent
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


def _copy_names(items: list[Item], source: LibraryContent, target: LibraryContent) -> None:
    """Copy the names that the source knows for identifiers, unless the target has its own."""
    used = {pid for item in items for pids in item.pids.values() for pid in pids}
    used |= {pid for item in items for creator in item.creators for pid in creator.pids}
    if used and target.schema.identifiers:
        known = {entity.pid for entity in target.entities()}
        for entity in source.entities():
            if entity.pid in used - known:
                target.save_entity(entity)
