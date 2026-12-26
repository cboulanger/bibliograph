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
    Schema,
    Search,
    ShownCreator,
    SortKey,
    Status,
    Types,
    Words,
    WriteResult,
    Years,
    new_key,
)
from bibliograph.plugin_api import NotFound as NoSuchObject
from zotero_replica import AccessDenied, Data, Json, Kind, Remote, has_file, now, opened_file, patch, safe_name
from zotero_replica import LibraryChanged as VersionChanged
from zotero_replica import NotFound as NotInZotero
from zotero_replica import attachment as new_attachment

from .convert import from_content, is_shown, shown_folders, to_content
from .errors import translated
from .service import Connection

BATCH_SIZE = 50
PAGE_SIZE = 100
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
        parse: Callable[[str, Schema], Search | None],
        emit: Callable[[LibraryChanged], None],
        report: Callable[[str], None],
    ):
        """
        Args:
            library_id: ID of the library
            connection: The connection of the library
            state: The same for all objects of this library
            schema: Types and fields
            parse: Translates what users enter to search for something
            emit: Announces changes
            report: Tells the clients that the rights to a library have changed
        """
        self._library_id = library_id
        self._connection = connection
        self._state = state
        self._schema = schema
        self._parse = parse
        self._emit = emit
        self._report = report

    @property
    def schema(self) -> Schema:
        return self._schema

    def can_edit(self) -> bool:
        with translated():
            return self._connection.access().can_write

    # Items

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
        return [self._item(found[key]) for key in keys if key in found and is_shown(found[key])]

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
                present = self._fetch(remote, Kind.ITEM, [change.key for change in batch if change.key])

                def build(change: ItemChange, old: Data | None) -> Data:
                    content = self._changed(change, old)
                    return from_content(old, content, self._schema, shown)

                results += self._write(remote, Kind.ITEM, batch, present, build, self._item)
        self._announce(items=[each.key for each in results if each.status is Status.SAVED], folders=False)
        return results

    def delete(self, versions: Mapping[str, int]) -> list[WriteResult[Item]]:
        results = self._delete(Kind.ITEM, versions, self._item)
        self._announce(items=[each.key for each in results if each.status is Status.SAVED], folders=False)
        return results

    def _address(self, query: ItemQuery) -> tuple[str, dict[str, str | int]]:
        """Where Zotero lists the items that a query asks for."""
        if query.pids:
            raise InvalidRequest(_NO_IDENTIFIERS)
        parameters: dict[str, str | int] = {
            "sort": _SORT[query.sort],
            "direction": "desc" if query.descending else "asc",
        }
        search = self._parse(query.search, self._schema)
        if search:
            parameters |= _conditions(search)
        if query.trashed:
            return "items/trash", parameters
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
        if change.statements:
            raise InvalidRequest("Items in this library cannot have relations")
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

    def _item(self, data: Data) -> Item:
        content = to_content(data, self._schema)
        version = data.get("version")
        return Item(
            **content.model_dump(exclude={"creators"}),
            creators=[
                ShownCreator(**each.model_dump(), name=_name(each.family, each.given)) for each in content.creators
            ],
            key=str(data["key"]),
            version=version if isinstance(version, int) else 0,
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

    def add_file(self, source: Path, name: str, media_type: str, parent: str) -> str:
        self._check_writable([])
        key = new_key()
        name = safe_name(name, key)
        with self._remote() as remote:
            data = {**new_attachment(name, media_type, _safe(parent)), "key": key, "version": 0}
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

    # Writing

    def _write[C: (ItemChange, FolderChange), T: (Item, Folder)](
        self,
        remote: Remote,
        kind: Kind,
        changes: Sequence[C],
        present: Mapping[str, Data],
        build: Callable[[C, Data | None], Data],
        show: Callable[[Data], T],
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
            if old is not None and old["version"] != change.version:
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
            sent.append((place, key, {**patch(new, old), "version": change.version}))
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
