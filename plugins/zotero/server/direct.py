"""Libraries without a local copy. Every call is passed on to Zotero's web API."""

import tempfile
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from itertools import batched
from pathlib import Path

from bibliograph.plugin_api import (
    AllOf,
    Changes,
    Contribution,
    Entity,
    EntityKind,
    Folder,
    FolderChange,
    Forbidden,
    InvalidRequest,
    Item,
    ItemChange,
    ItemContent,
    ItemFile,
    ItemPage,
    ItemQuery,
    ItemRow,
    LibraryChanged,
    LibraryContent,
    ObjectKind,
    PrivatePredicates,
    Schema,
    Search,
    ShownCreator,
    SortKey,
    Status,
    Types,
    Words,
    WriteResult,
    Years,
    arrange_statements,
    new_key,
    problem_of_statements,
)
from bibliograph.plugin_api import NotFound as NoSuchObject
from zotero_replica import (
    AccessDenied,
    Data,
    Json,
    Kind,
    Remote,
    authorship_of,
    data_of,
    has_file,
    now,
    opened_file,
    patch,
    safe_name,
)
from zotero_replica import LibraryChanged as VersionChanged
from zotero_replica import NotFound as NotInZotero
from zotero_replica import attachment as new_attachment

from .convert import from_content, is_shown, shown_folders, title_of, to_content
from .errors import translated
from .people import person_of
from .relations import MARK, Plan, Translator, is_relations_note
from .service import Connection

BATCH_SIZE = 50
PAGE_SIZE = 100
FEW_ITEMS = 3
"""Up to this number, items are asked one by one for their notes with statements"""
ATTEMPTS = 3
SHOWN_CREATORS = 3
FOLDERS_LIFETIME = 5.0
"""Seconds. The client asks for the folders and their numbers of items at the same time"""

_SORT = {
    SortKey.CREATORS: "creator",
    SortKey.TITLE: "title",
    SortKey.YEAR: "date",
    SortKey.PUBLICATION: "publicationTitle",
    SortKey.TYPE: "itemType",
    SortKey.MODIFIED: "dateModified",
}
_TOO_DIFFICULT = "Zotero itself can only search for words in titles and names, for a year and for types. For everything else, an administrator can give this library a local copy"
_CHANGED = "Somebody else has changed this in the meantime"
_DELETED = "This does not exist any more"
_PRIVATE = "Relations or details of this kind are private. This library is only in Zotero, where others could read them. An administrator can give it a local copy"
_NO_IDENTIFIERS = "Names in this library cannot have identifiers, because Zotero does not know them"


class DirectState:
    """What is remembered about a library between two calls."""

    def __init__(self) -> None:
        self.version: int | None = None
        """The version that the clients have seen last"""
        self.folders: tuple[float, list[Data]] | None = None


class DirectLibrary(LibraryContent):
    """A library in Zotero, for all users with the same key."""

    def __init__(
        self,
        library_id: str,
        connection: Connection,
        state: DirectState,
        schema: Schema,
        translator: Translator,
        parse: Callable[[str, Schema], Search | None],
        emit: Callable[[LibraryChanged], None],
        report: Callable[[str], None],
        private: Callable[[], PrivatePredicates],
    ):
        """
        Args:
            library_id: ID of the library
            connection: The connection of the library
            state: The same for all objects of this library
            schema: Types and fields
            translator: Translates statements
            parse: Translates what users enter to search for something
            emit: Announces changes
            report: Tells the clients that the rights to a library have changed
            private: Tells which statements Zotero must not receive
        """
        self._library_id = library_id
        self._connection = connection
        self._state = state
        self._schema = schema
        self._translator = translator
        self._parse = parse
        self._emit = emit
        self._report = report
        self._private = private

    @property
    def schema(self) -> Schema:
        return self._schema

    def can_edit(self) -> bool:
        with translated():
            return self._connection.access().can_write

    # Items

    def can_read_all(self) -> bool:
        return False

    def find(self, query: ItemQuery) -> ItemPage:
        if query.parent:
            found = [item for item in self.children([query.parent]) if item.trashed == query.trashed]
            return ItemPage(
                total=len(found), items=[self._row_of(item) for item in found[query.offset :][: query.limit]]
            )
        path, parameters = self._address(query)
        objects: list[Data] = []
        total = 0
        with self._remote() as remote:
            while len(objects) < query.limit:
                limit = min(PAGE_SIZE, query.limit - len(objects))
                start = query.offset + len(objects)
                page = remote.query(Kind.ITEM, {**parameters, "start": start, "limit": limit}, path)
                objects += page.objects
                total = page.total
                if not page.objects or start + len(page.objects) >= total:
                    break
        return ItemPage(total=total, items=[self._row(each) for each in objects])

    def find_keys(self, query: ItemQuery) -> list[str]:
        if query.parent:
            return [row.key for row in self.find(query.model_copy(update={"offset": 0, "limit": 1000})).items]
        path, parameters = self._address(query)
        with self._remote() as remote:
            return remote.query_keys(parameters, path)

    def get(self, keys: Sequence[str]) -> list[Item]:
        with self._remote() as remote:
            found = self._fetch(remote, Kind.ITEM, keys)
            notes = self._notes(remote, list(found))
        return [self._item(found[key], notes.get(key, ())) for key in keys if key in found and is_shown(found[key])]

    def contributions(self, keys: Sequence[str]) -> dict[str, list[Contribution]]:
        """Only what Zotero itself knows. It does not say when the last editor has changed the item."""
        result: dict[str, list[Contribution]] = {}
        with self._remote() as remote:
            for batch in batched(keys, BATCH_SIZE, strict=False):
                for entry in remote.query_objects(Kind.ITEM, batch).objects:
                    data, known = data_of(entry), authorship_of(entry)
                    creator, editor = person_of(known.creator), person_of(known.editor)
                    found = result.setdefault(str(data["key"]), [])
                    if creator:
                        time = str(data.get("dateAdded", ""))
                        found.append(Contribution(creator.id, "created", time, creator.name, creator.address))
                    if editor:
                        found.append(Contribution(editor.id, "modified", "", editor.name, editor.address))
        return result

    def children(self, keys: Sequence[str]) -> list[Item]:
        found: list[Data] = []
        with self._remote() as remote:
            if len(keys) > 1:
                # Most items of a long list have no children, and each question takes time
                keys = [
                    each["key"]
                    for batch in batched(keys, BATCH_SIZE, strict=False)
                    for each in remote.query(Kind.ITEM, {"itemKey": ",".join(batch), "limit": BATCH_SIZE}).objects
                    if isinstance(each["key"], str) and _object(each.get("meta")).get("numChildren")
                ]
            for key in keys:
                try:
                    page = remote.query_all(Kind.ITEM, {}, f"items/{_safe(key)}/children")
                except NotInZotero:
                    continue
                found += [_data(each) for each in page.objects]
        items = [self._item(each) for each in found if is_shown(each) and not each.get("deleted")]
        return sorted(items, key=lambda item: (item.created, item.key))

    def save(self, changes: Sequence[ItemChange]) -> list[WriteResult[Item]]:
        self._check_writable([change.key for change in changes])
        results: list[WriteResult[Item]] = []
        with self._remote() as remote:
            shown = shown_folders(self._all_folders(remote))
            for batch in batched(changes, BATCH_SIZE, strict=False):
                results += self._save_batch(remote, batch, shown)
        self._announce(items=[each.key for each in results if each.status is Status.SAVED], folders=False)
        return results

    def _save_batch(self, remote: Remote, batch: Sequence[ItemChange], shown: set[str]) -> list[WriteResult[Item]]:
        present = self._fetch(remote, Kind.ITEM, [change.key for change in batch if change.key])
        notes = self._notes(remote, list(present))
        changes = [change if change.key else change.model_copy(update={"key": new_key()}) for change in batch]
        titles = self._titles(remote, changes)
        plans: dict[str, Plan] = {}

        def build(change: ItemChange, old: Data | None) -> Data:
            key = str(change.key)
            data = {**from_content(old, self._changed(change, old), self._schema, shown), "key": key}
            if change.statements is not None:
                own = notes.get(key, [])
                before = self._translator.read(old, own).statements if old else []
                statements = arrange_statements(change.statements, before)
                if problem := problem_of_statements(statements, self._library_id, key):
                    raise InvalidRequest(problem)
                # Those from before they were private stay, because they would be lost
                new = [each for each in statements if each not in before]
                if self._private().public(new) != new:
                    raise InvalidRequest(_PRIVATE)
                plan = self._translator.plan(
                    data, own, statements, titles, [each for each in before if each not in statements]
                )
                if plan.relations is not None:
                    data["relations"] = plan.relations
                if plan.notes or plan.added or plan.removed:
                    plans[key] = plan
            return data

        def is_current(change: ItemChange, old: Data) -> bool:
            # Lists do not know the notes. Whoever changes the statements must have seen them
            seen = [_version(old, notes.get(str(old["key"]), ()))]
            return change.version in (seen if change.statements is not None else [*seen, old["version"]])

        def show(data: Data) -> Item:
            return self._item(data, notes.get(str(data["key"]), ()))

        results = self._write(remote, Kind.ITEM, changes, present, build, show, is_current)
        saved = [result.key for result in results if result.status is Status.SAVED]
        plans = {key: plan for key, plan in plans.items() if key in saved}
        if not plans:
            return results
        failed = self._write_notes(remote, plans)
        self._relate_back(remote, plans)
        # The notes and the relations of others have changed the versions
        present = self._fetch(remote, Kind.ITEM, saved)
        notes = self._notes(remote, saved)
        for result in results:
            if result.key in present:
                result.current = show(present[result.key])
            if result.key in failed:
                result.status, result.message = failed[result.key]
        return results

    def _write_notes(self, remote: Remote, plans: Mapping[str, Plan]) -> dict[str, tuple[Status, str]]:
        """Write the notes with statements, and return what went wrong by the keys of the items."""
        failed: dict[str, tuple[Status, str]] = {}
        for batch in batched(
            [(key, note) for key, plan in plans.items() for note in plan.notes], BATCH_SIZE, strict=False
        ):
            # Only the text and the trash can have changed. A new note has no version yet
            objects: list[Data] = [
                {
                    name: value
                    for name, value in note.items()
                    if "version" not in note or name in ("key", "version", "itemType", "note", "deleted")
                }
                for _, note in batch
            ]
            for number, (code, message) in remote.write(Kind.ITEM, objects).failed.items():
                changed = code in (404, 412)
                failed[batch[number][0]] = (
                    Status.CONFLICT if changed else Status.REFUSED,
                    _CHANGED if changed else message,
                )
        return failed

    def _relate_back(self, remote: Remote, plans: Mapping[str, Plan]) -> None:
        """Let the other items know about relations, as Zotero does. If somebody changes them all the time, one end is missing."""
        waiting = {
            (other, key): other in plan.added for key, plan in plans.items() for other in plan.added | plan.removed
        }
        for _ in range(ATTEMPTS):
            keys = list(dict.fromkeys(other for other, _ in waiting))
            found = self._fetch(remote, Kind.ITEM, keys)
            changed = []
            for other, old in found.items():
                new = old
                for (each, key), is_related in waiting.items():
                    if each == other:
                        new = self._translator.related_back(new, key, is_related=is_related)
                if new != old:
                    changed.append({"key": other, "version": old["version"], "relations": new["relations"]})
            again: set[Json] = set()
            for batch in batched(changed, BATCH_SIZE, strict=False):
                failed = remote.write(Kind.ITEM, batch).failed
                again |= {batch[number]["key"] for number, (code, _) in failed.items() if code == 412}
            waiting = {pair: is_related for pair, is_related in waiting.items() if pair[0] in again}
            if not waiting:
                return

    def _notes(self, remote: Remote, keys: Sequence[str]) -> dict[str, list[Data]]:
        """The notes with the statements of items, by the keys of the items."""
        found: list[Data] = []
        if len(keys) <= FEW_ITEMS:
            for key in keys:
                try:
                    page = remote.query_all(Kind.ITEM, {}, f"items/{_safe(key)}/children")
                except NotInZotero:
                    continue
                found += [_data(each) for each in page.objects]
        else:
            # All of them are less than the children of many items
            found = [_data(each) for each in remote.query_all(Kind.ITEM, {"tag": MARK}).objects]
        notes: dict[str, list[Data]] = {}
        for note in found:
            if is_relations_note(note) and not note.get("deleted"):
                notes.setdefault(str(note["parentItem"]), []).append(note)
        return {key: notes[key] for key in keys if key in notes}

    def _titles(self, remote: Remote, changes: Sequence[ItemChange]) -> dict[str, str]:
        """The titles of the items in this library that new statements mention, by their keys."""
        statements = [each for change in changes for each in change.statements or ()]
        entries = [entry for each in statements for entry in (each, *each.qualifiers)]
        keys = {entry.object for entry in entries if entry.kind is ObjectKind.ITEM}
        return {key: title_of(each, self._schema) for key, each in self._fetch(remote, Kind.ITEM, sorted(keys)).items()}

    def delete(self, versions: Mapping[str, int]) -> list[WriteResult[Item]]:
        results = self._delete(Kind.ITEM, versions, self._item)
        self._announce(items=[each.key for each in results if each.status is Status.SAVED], folders=False)
        return results

    def _address(self, query: ItemQuery) -> tuple[str, dict[str, str | int]]:
        """Where Zotero lists the items that a query asks for."""
        if query.pids:
            raise InvalidRequest(_NO_IDENTIFIERS)
        if query.among is not None:
            raise InvalidRequest("This needs a copy of the library in Bibliograph")
        parameters: dict[str, str | int] = {
            "sort": _SORT[query.sort],
            "direction": "desc" if query.descending else "asc",
        }
        search = self._parse(query.search, self._schema)
        if search:
            parameters |= _conditions(search)
        if query.trashed:
            # A note without relations goes to the trash
            return "items/trash", {**parameters, "tag": f"-{MARK}"}
        if query.folder:
            return f"collections/{_safe(query.folder)}/items/top", parameters
        return "items/top", parameters

    def _changed(self, change: ItemChange, old: Data | None) -> ItemContent:
        """The item after a change, or an error if it makes no sense."""
        content = to_content(old, self._schema) if old else ItemContent(type=change.type or "")
        content.type = change.type or content.type
        info = self._schema.types.get(content.type)
        if info is None:
            raise InvalidRequest(f"There is no type '{content.type}' in this library")
        if any(change.pids.values()) or any(creator.pids for creator in change.creators or ()):
            raise InvalidRequest(_NO_IDENTIFIERS)
        fields = {**content.fields, **{name: value.strip() for name, value in change.fields.items()}}
        content.fields = {name: value for name, value in fields.items() if value}
        unknown = content.fields.keys() - set(info.fields)
        if unknown:
            raise InvalidRequest(f"The type '{content.type}' has no field '{min(unknown)}'")
        if "parent" in change.model_fields_set:
            content.parent = change.parent
        if change.creators is not None:
            content.creators = [
                creator.model_copy(
                    update={
                        "family": creator.family.strip(),
                        "given": None if creator.given is None else creator.given.strip(),
                    }
                )
                for creator in change.creators
            ]
        if change.tags is not None:
            content.tags = list(dict.fromkeys(tag.strip() for tag in change.tags if tag.strip()))
        if change.folders is not None:
            content.folders = sorted(set(change.folders))
        if change.trashed is not None:
            content.trashed = change.trashed
        return content

    def _item(self, data: Data, notes: Sequence[Data] = ()) -> Item:
        content = to_content(data, self._schema)
        content.statements = self._translator.read(data, notes).statements
        return Item(
            **content.model_dump(exclude={"creators"}),
            creators=[
                ShownCreator(**each.model_dump(), name=_name(each.family, each.given)) for each in content.creators
            ],
            key=str(data["key"]),
            version=_version(data, notes),
            created=str(data.get("dateAdded", "")),
            modified=str(data.get("dateModified", "")),
        )

    def _row(self, entry: Data) -> ItemRow:
        year = str(_object(entry.get("meta")).get("parsedDate", ""))[:4]
        return self._row_of(self._item(_data(entry)), year)

    def _row_of(self, item: Item, year: str = "") -> ItemRow:
        def text(base: str) -> str:
            return item.fields.get(self._schema.field_for(item.type, base) or "", "")

        names = [creator.name for creator in item.creators if creator.role == item.creators[0].role]
        return ItemRow(
            key=item.key,
            version=item.version,
            type=item.type,
            title=text("title"),
            creators="; ".join(names[:SHOWN_CREATORS]) + (" et al." if len(names) > SHOWN_CREATORS else ""),
            year=year,
            publication=text("publicationTitle"),
            modified=item.modified,
        )

    # Folders

    def folders(self) -> list[Folder]:
        with self._remote() as remote:
            folders = self._all_folders(remote)
        shown = shown_folders(folders)
        return sorted(
            (_folder(each) for each in folders if each["key"] in shown),
            key=lambda folder: (folder.name.casefold(), folder.key),
        )

    def count_by_folder(self) -> dict[str, int]:
        with self._remote() as remote:
            folders = self._all_folders(remote)
        shown = shown_folders(folders)
        numbers = {str(each["key"]): each.get("numItems") for each in folders if each["key"] in shown}
        return {key: number for key, number in numbers.items() if isinstance(number, int) and number}

    def save_folders(self, changes: Sequence[FolderChange]) -> list[WriteResult[Folder]]:
        self._check_writable([change.key for change in changes])

        def build(change: FolderChange, old: Data | None) -> Data:
            name = (str(old["name"]) if old else "") if change.name is None else change.name.strip()
            if not name:
                raise InvalidRequest("The folder needs a name")
            parent = change.parent if "parent" in change.model_fields_set or not old else old.get("parentCollection")
            return {**(old or {}), "name": name, "parentCollection": parent or False}

        results: list[WriteResult[Folder]] = []
        with self._remote() as remote:
            for batch in batched(changes, BATCH_SIZE, strict=False):
                present = self._fetch(remote, Kind.COLLECTION, [change.key for change in batch if change.key])
                results += self._write(remote, Kind.COLLECTION, batch, present, build, _folder)
        self._announce(items=[], folders=True)
        return results

    def delete_folders(self, versions: Mapping[str, int]) -> list[WriteResult[Folder]]:
        results = self._delete(Kind.COLLECTION, versions, _folder)
        self._announce(items=[], folders=True)
        return results

    def _all_folders(self, remote: Remote) -> list[Data]:
        """All folders of the library, each with `numItems`."""
        known = self._state.folders
        if known and time.monotonic() - known[0] < FOLDERS_LIFETIME:
            return known[1]
        page = remote.query_all(Kind.COLLECTION, {})
        folders = [{**_data(each), "numItems": _object(each.get("meta")).get("numItems", 0)} for each in page.objects]
        self._state.folders = (time.monotonic(), folders)
        return folders

    # Names. Zotero has no place for identifiers

    def entities(self, kind: EntityKind | None = None) -> list[Entity]:
        return []

    def save_entity(self, entity: Entity) -> None:
        raise InvalidRequest(_NO_IDENTIFIERS)

    def delete_entity(self, pid: str) -> None:
        raise InvalidRequest(_NO_IDENTIFIERS)

    # Changes

    def changes(self, since: int) -> Changes:
        with self._remote() as remote:
            items, version = remote.versions(Kind.ITEM, since)
            folders, _ = remote.versions(Kind.COLLECTION, since)
            deleted = remote.deletions(since)[0] if since else {}
        return Changes(
            version=version,
            items=list(items),
            folders=list(folders),
            deleted_items=deleted.get("items", []),
            deleted_folders=deleted.get("collections", []),
        )

    def refresh(self) -> None:
        with translated():
            if self._connection.recheck():
                self._report(self._library_id)
        with self._remote() as remote:
            version = remote.query(Kind.ITEM, {"limit": 1}).version
        before, self._state.version = self._state.version, version
        if before not in (None, version):
            self._state.folders = None
            self._emit(LibraryChanged(library=self._library_id, version=version, many=True, folders=True))

    def _announce(self, *, items: list[str], folders: bool) -> None:
        self._state.folders = None
        if items or folders:
            with self._remote() as remote:
                version = remote.query(Kind.ITEM, {"limit": 1}).version
            self._emit(LibraryChanged(library=self._library_id, version=version, items=tuple(items), folders=folders))

    # Files

    def can_add_files(self) -> bool:
        with translated():
            return self._connection.access().can_write_files

    @contextmanager
    def open_file(self, key: str) -> Iterator[ItemFile]:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "file"
            with self._remote() as remote:
                data = self._fetch(remote, Kind.ITEM, [key]).get(key)
                if data is None or not has_file(data):
                    raise NoSuchObject("There is no such file")
                remote.download(key, target)
            file = opened_file(target, data)
            yield ItemFile(file.path, file.name, file.content_type)

    def add_file(self, source: Path, name: str, media_type: str, parent: str | None, key: str = "") -> str:
        self._check_writable([])
        key = key or new_key()
        name = safe_name(name, key)
        with self._remote() as remote:
            data = {**new_attachment(name, media_type, _safe(parent) if parent else None), "key": key, "version": 0}
            written = remote.write(Kind.ITEM, [data])
            if written.failed:
                raise InvalidRequest(written.failed[0][1] or "Zotero has refused the file")
            try:
                remote.upload(key, source, name, int(time.time() * 1000), "")
            except Exception:
                # An attachment without its file is of no use
                remote.delete(Kind.ITEM, [key], written.version)
                raise
        self._announce(items=[key], folders=False)
        return key

    def replace_file(self, key: str, source: Path, seen: str) -> None:
        self._check_writable([])
        with self._remote() as remote:
            data = self._fetch(remote, Kind.ITEM, [key]).get(key)
            if data is None or not has_file(data):
                raise NoSuchObject("There is no such file")
            # Zotero compares the checksum. For a packed web page, it is not that of the file that was opened
            remote.upload(key, source, safe_name(str(data.get("filename", "")), key), int(time.time() * 1000), seen)
        self._announce(items=[key], folders=False)

    # Writing

    def _write[C: (ItemChange, FolderChange), T: (Item, Folder)](
        self,
        remote: Remote,
        kind: Kind,
        changes: Sequence[C],
        present: Mapping[str, Data],
        build: Callable[[C, Data | None], Data],
        show: Callable[[Data], T],
        is_current: Callable[[C, Data], bool] = lambda change, old: old["version"] == change.version,
    ) -> list[WriteResult[T]]:
        """Send up to 50 changes, and return a result for each."""
        results: dict[int, WriteResult[T]] = {}
        sent: list[tuple[int, str, Data]] = []
        for place, change in enumerate(changes):
            key = change.key or new_key()
            old = present.get(key)
            if old is None and change.version:
                results[place] = WriteResult(key=key, status=Status.MISSING, message=_DELETED)
                continue
            if old is not None and not is_current(change, old):
                results[place] = WriteResult(key=key, status=Status.CONFLICT, current=show(old), message=_CHANGED)
                continue
            try:
                new = {**build(change, old), "key": key}
            except InvalidRequest as error:
                results[place] = WriteResult(key=key, status=Status.INVALID, message=error.message)
                continue
            if old is not None and old == new:
                results[place] = WriteResult(key=key, status=Status.SAVED, current=show(old))
                continue
            if kind is Kind.ITEM:
                new["dateModified"] = now()
            sent.append((place, key, {**patch(new, old), "version": old["version"] if old else 0}))
        if sent:
            written = remote.write(kind, [data for _, _, data in sent])
            refused = self._fetch(remote, kind, [sent[number][1] for number in written.failed])
            for number, (place, key, _) in enumerate(sent):
                if number in written.failed:
                    code, message = written.failed[number]
                    status = {412: Status.CONFLICT, 404: Status.MISSING}.get(code, Status.REFUSED)
                    now_there = refused.get(key)
                    results[place] = WriteResult(
                        key=key,
                        status=Status.MISSING if status is Status.CONFLICT and now_there is None else status,
                        current=show(now_there) if now_there else None,
                        message={Status.CONFLICT: _CHANGED, Status.MISSING: _DELETED}.get(status, message),
                    )
                else:
                    stored = written.saved.get(number) or present[key]
                    results[place] = WriteResult(key=key, status=Status.SAVED, current=show(stored))
        return [results[place] for place in range(len(changes))]

    def _delete[T: (Item, Folder)](
        self, kind: Kind, versions: Mapping[str, int], show: Callable[[Data], T]
    ) -> list[WriteResult[T]]:
        self._check_writable(list(versions))
        results: dict[str, WriteResult[T]] = {}
        with self._remote() as remote:
            for batch in batched(versions.items(), BATCH_SIZE, strict=False):
                results |= self._delete_batch(remote, kind, dict(batch), show)
        return [results[key] for key in versions]

    def _delete_batch[T: (Item, Folder)](
        self, remote: Remote, kind: Kind, versions: Mapping[str, int], show: Callable[[Data], T]
    ) -> dict[str, WriteResult[T]]:
        for attempt in range(1, ATTEMPTS + 1):
            objects, version = remote.objects(kind, [_safe(key) for key in versions])
            present = {str(each["key"]): each for each in objects}
            changed = {key for key, each in present.items() if each["version"] != versions[key]}
            if changed and kind is Kind.ITEM:
                notes = self._notes(remote, sorted(changed))
                changed = {key for key in changed if _version(present[key], notes.get(key, ())) != versions[key]}
            gone = [key for key in present if key not in changed]
            try:
                if gone:
                    remote.delete(kind, gone, version)
            except VersionChanged:
                # Zotero checks the version of the whole library, so another change is enough
                if attempt == ATTEMPTS:
                    raise
                continue
            return {
                key: WriteResult(key=key, status=Status.CONFLICT, current=show(present[key]), message=_CHANGED)
                if key in changed
                else WriteResult(key=key, status=Status.SAVED)
                for key in versions
            }
        raise AssertionError("The last attempt returns or raises")

    # Helpers

    @contextmanager
    def _remote(self) -> Iterator[Remote]:
        with translated(), self._connection.remote() as remote:
            try:
                yield remote
            except AccessDenied:
                self._connection.forget_access()
                raise

    @staticmethod
    def _fetch(remote: Remote, kind: Kind, keys: Sequence[str]) -> dict[str, Data]:
        """Objects by their keys, with `version`. Those that do not exist are missing."""
        found: dict[str, Data] = {}
        for batch in batched([key for key in keys if key.isalnum()], BATCH_SIZE, strict=False):
            found |= {str(each["key"]): each for each in remote.objects(kind, batch)[0]}
        return found

    def _check_writable(self, keys: Sequence[str | None]) -> None:
        if not self.can_edit():
            raise Forbidden("You cannot change this library")
        known = [key for key in keys if key]
        if len(set(known)) < len(known):
            raise InvalidRequest("Each object can be changed only once at a time")


def _conditions(search: Search) -> dict[str, str | int]:
    """The parameters of the web API for a search. It knows only a few conditions."""
    words: list[str] = []
    types: set[str] | None = None
    for part in search.parts if isinstance(search, AllOf) else [search]:
        if isinstance(part, Words) and part.places is None:
            text = part.text.replace('"', " ").strip()
            words.append(f'"{text}"' if " " in text else text)
        elif isinstance(part, Years) and part.first and part.first == part.last:
            words.append(part.first)
        elif isinstance(part, Types) and types is None:
            types = set(part.types)
        else:
            raise InvalidRequest(_TOO_DIFFICULT)
    parameters: dict[str, str | int] = {}
    if words:
        parameters["q"] = " ".join(words)
    if types is not None:
        parameters["itemType"] = " || ".join(sorted(types))
    return parameters


def _safe(key: str) -> str:
    """A key as a part of an address."""
    if not key.isascii() or not key.isalnum():
        raise NoSuchObject(_DELETED)
    return key


def _version(data: Data, notes: Sequence[Data] = ()) -> int:
    """The version of an item, which changes also with its statements. In Zotero, the numbers count for the whole library."""
    versions = [each.get("version") for each in (data, *notes)]
    return max(version if isinstance(version, int) else 0 for version in versions)


def _folder(data: Data) -> Folder:
    parent, version = data.get("parentCollection"), data.get("version")
    return Folder(
        key=str(data["key"]),
        version=version if isinstance(version, int) else 0,
        name=str(data.get("name", "")),
        parent=parent if isinstance(parent, str) and parent else None,
    )


def _name(family: str, given: str | None) -> str:
    return ", ".join(part for part in (family, given) if part)


def _data(entry: Data) -> Data:
    return {**_object(entry.get("data")), "version": entry.get("version")}


def _object(value: Json) -> Data:
    return value if isinstance(value, dict) else {}
