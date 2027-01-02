"""The content of a library: checks changes, passes them on to the other system if there is one, and stores them."""

import threading
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from itertools import batched
from pathlib import Path

from bibliograph.plugin_api import (
    Authorities,
    Changes,
    Conflict,
    Contribution,
    Creator,
    Database,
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
    LibraryChanged,
    LibraryContent,
    NotFound,
    OriginalItem,
    PrivatePredicates,
    RemoteChanges,
    RemoteFolder,
    RemoteItem,
    RemoteLibrary,
    RemoteResult,
    Schema,
    Search,
    Statement,
    Status,
    WriteResult,
    arrange_statements,
    file_version,
    new_key,
    problem_of_statements,
)
from zotero_storage import is_key, safe_name

from .copy import Copy, FileRecord, Stored
from .files import LibraryFiles

BATCH_SIZE = 500
LISTED_ITEMS = 100
"""An event lists at most this number of items"""

DELETED = "This does not exist any more"
FILE_NAME = "filename"
CHANGED = "Somebody else has changed this in the meantime"


@dataclass(frozen=True)
class _Write[T]:
    """A change that was checked and can be carried out."""

    key: str
    old: Stored[T] | None
    new: T | None
    """Null: the object is deleted"""

    @property
    def remote_version(self) -> int:
        """The version in the other system that the change is based on."""
        return self.old.remote_version if self.old else 0


class Content(LibraryContent):
    """One library. Its file has all the data, also if the content belongs to another system."""

    def __init__(
        self,
        library_id: str,
        database: Database,
        schema: Schema,
        remote: RemoteLibrary | None,
        parse: Callable[[str, Schema], Search | None],
        lock: threading.RLock,
        emit: Callable[[LibraryChanged], None],
        authorities: Authorities | None,
        files: Callable[[], LibraryFiles],
        among: Callable[[str, LibraryContent], Collection[str]],
        private: Callable[[], PrivatePredicates],
        person: str = "",
        records: bool = False,
    ):
        """
        Args:
            library_id: ID of the library
            database: File of the library
            schema: Types and fields
            remote: The other system that the content belongs to
            parse: Translates what users enter to search for something
            lock: Held while something is written, the same for all users of the library
            emit: Announces changes
            authorities: Knows names from authority files
            files: Returns the files of a library of our own
            among: Returns the keys of the items in an `ItemSet`
            private: Tells which statements the other system must not receive
            person: ID of the user who is noted for new and changed items. Empty: nobody
            records: Whether to note who has worked in the other system
        """
        self._library_id = library_id
        self._database = database
        self._schema = schema
        self._remote = remote
        self._parse = parse
        self._lock = lock
        self._emit = emit
        self._authorities = authorities
        self._files = files
        self._among = among
        self._private = private
        self._person = person
        self._records = records

    # Reading

    @property
    def schema(self) -> Schema:
        return self._schema

    def can_edit(self) -> bool:
        return self._remote is None or self._remote.can_edit()

    def find(self, query: ItemQuery) -> ItemPage:
        search = self._parse(query.search, self._schema)
        among = None if query.among is None else self._among(query.among, self)
        with self._reading() as copy:
            return copy.find(query, search, self._equivalents(query.pids), among)

    def find_keys(self, query: ItemQuery) -> list[str]:
        search = self._parse(query.search, self._schema)
        among = None if query.among is None else self._among(query.among, self)
        with self._reading() as copy:
            return copy.find_keys(query, search, self._equivalents(query.pids), among)

    def get(self, keys: Sequence[str]) -> list[Item]:
        with self._reading() as copy:
            found = copy.items(keys)
        return [found[key].current for key in keys if key in found]

    def children(self, keys: Sequence[str]) -> list[Item]:
        with self._reading() as copy:
            wanted = copy.children(keys)
            found = copy.items(wanted)
        return [found[key].current for key in wanted]

    def referring(self, objects: Sequence[str]) -> list[Item]:
        with self._reading() as copy:
            wanted = copy.referring(objects)
            found = copy.items(wanted)
        return [found[key].current for key in wanted]

    def contributions(self, keys: Sequence[str]) -> dict[str, list[Contribution]]:
        with self._reading() as copy:
            return copy.contributions(keys)

    def folders(self) -> list[Folder]:
        with self._reading() as copy:
            return [stored.current for stored in copy.folders()]

    def count_by_folder(self, without: Collection[str] = ()) -> dict[str, int]:
        """See `LibraryContent`.

        Args:
            without: Types of items that do not count
        """
        with self._reading() as copy:
            return copy.count_by_folder(without)

    def entities(self, kind: EntityKind | None = None) -> list[Entity]:
        with self._reading() as copy:
            return copy.entities(kind)

    def changes(self, since: int) -> Changes:
        with self._reading() as copy:
            return copy.changes(since)

    # Items

    def save(self, changes: Sequence[ItemChange]) -> list[WriteResult[Item]]:
        self._check_writable([change.key for change in changes if change.key])
        results: list[WriteResult[Item]] = []
        with self._lock:
            for batch in batched(changes, self._batch_size, strict=False):
                results += self._save_batch(batch)
        return results

    def delete(self, versions: Mapping[str, int]) -> list[WriteResult[Item]]:
        self._check_writable(list(versions))
        results: list[WriteResult[Item]] = []
        with self._lock:
            for batch in batched(versions.items(), self._batch_size, strict=False):
                with self._reading() as copy:
                    stored = copy.items([key for key, _ in batch])
                checked = [_check_delete(key, version, stored.get(key)) for key, version in batch]
                results += self._carry_out(checked, self._send_items, _store_item, _read_items)
        return results

    def _save_batch(self, changes: Sequence[ItemChange]) -> list[WriteResult[Item]]:
        with self._reading() as copy:
            stored = copy.items([key for change in changes for key in (change.key, change.parent) if key])
            above = {item.current.parent for item in stored.values() if item.current.parent} - stored.keys()
            stored |= copy.items(list(above))
            folders = {folder.current.key for folder in copy.folders()}
        parents = {key for key, item in stored.items() if item.current.parent is None}
        checked: list[_Write[Item] | WriteResult[Item]] = []
        for change in changes:
            entry = self._check_item(change, stored, folders, parents)
            checked.append(entry)
            if isinstance(entry, _Write) and entry.new and entry.new.parent is None:
                parents.add(entry.key)  # Notes that follow in the same call can belong to it
        return self._carry_out(checked, self._send_items, _store_item, _read_items)

    def _check_item(
        self, change: ItemChange, stored: Mapping[str, Stored[Item]], folders: set[str], parents: set[str]
    ) -> _Write[Item] | WriteResult[Item]:
        key = change.key or new_key()
        old = stored.get(key)
        problem = _check_version(key, change.version, old)
        if problem:
            return problem

        before = old.current if old else None
        content = ItemContent.model_validate(before.model_dump()) if before else ItemContent(type=change.type or "")
        content.type = change.type or content.type
        if "parent" in change.model_fields_set:
            content.parent = change.parent
        content.fields = _merged(content.fields, {name: value.strip() for name, value in change.fields.items()})
        if before and FILE_NAME in before.fields:
            content.fields[FILE_NAME] = before.fields[FILE_NAME]  # Files cannot be renamed
        # An identifier belongs to a printed name, and goes with it
        content.pids = {
            name: pids for name, pids in _merged(content.pids, change.pids).items() if name in content.fields
        }
        if change.creators is not None:
            content.creators = [_stripped(creator) for creator in change.creators]
        if change.tags is not None:
            content.tags = list(dict.fromkeys(tag.strip() for tag in change.tags if tag.strip()))
        if change.folders is not None:
            content.folders = sorted(set(change.folders))
        if change.statements is not None:
            content.statements = arrange_statements(change.statements, before.statements if before else [])
        if change.trashed is not None:
            content.trashed = change.trashed

        message = self._problem(key, content, before, folders, parents)
        if message:
            return WriteResult(key=key, status=Status.INVALID, message=message)
        now = _now()
        new = Item.model_validate(
            {
                **content.model_dump(exclude={"creators"}),
                "creators": [{**creator.model_dump(), "name": ""} for creator in content.creators],
                "key": key,
                "version": 0,
                "created": before.created if before else now,
                "modified": now,
            }
        )
        if before and _content(new) == _content(before):
            return WriteResult(key=key, status=Status.SAVED, current=before)
        return _Write(key, old, new)

    def _problem(
        self, key: str, content: ItemContent, before: Item | None, folders: set[str], parents: set[str]
    ) -> str | None:
        """Why the content cannot be stored, or None."""
        info = self._schema.types.get(content.type)
        if info is None:
            return f"There is no type '{content.type}' in this library"
        # What was there before may stay, because another system can know more than the schema
        old_fields = before.fields.keys() if before and before.type == content.type else set()
        old_roles = {creator.role for creator in before.creators} if before and before.type == content.type else set()
        unknown = content.fields.keys() - set(info.fields) - old_fields
        if unknown:
            return f"The type '{content.type}' has no field '{min(unknown)}'"
        for name in content.pids:
            if name not in self._schema.fields or self._schema.fields[name].names is None:
                return f"The field '{name}' cannot have an identifier"
        for creator in content.creators:
            if creator.role not in info.creators and creator.role not in old_roles:
                return f"The type '{content.type}' has no role '{creator.role}'"
            if not creator.family and not creator.given:
                return "A name is empty"
        if content.statements:
            if not self._schema.statements:
                return "Items in this library cannot have relations"
            message = problem_of_statements(content.statements, self._library_id, key)
            if message:
                return message
        if content.parent is not None and (content.parent == key or content.parent not in parents):
            return "There is no item that this could belong to"
        if set(content.folders) - folders:
            return "There is no such folder"
        return None

    def _send_items(self, remote: RemoteLibrary, writes: Sequence[_Write[Item]]) -> dict[str, RemoteResult]:
        private = self._private()

        def outside(item: Item) -> ItemContent:
            content = _content(item)
            content.pids = {}
            content.statements = private.public(content.statements) if remote.keeps_statements else []
            for creator in content.creators:
                creator.pids = []
            return content

        def may_know_more(write: _Write[Item]) -> bool:
            """Whether the other system can have private statements, from a time when they were not private."""
            old = write.old.current.statements if write.old else []
            return remote.keeps_statements and private.public(old) != old

        def is_news(write: _Write[Item]) -> bool:
            # The other system does not know identifiers, and often no statements, so it need not hear about them
            if not write.old or not write.new or outside(write.old.current) != outside(write.new):
                return True
            return may_know_more(write) and bool(_removed(write))

        changed = [
            RemoteItem(
                key=write.key,
                version=write.remote_version,
                content=outside(write.new),
                has_statements=not write.old
                or write.old.current.statements != write.new.statements
                or may_know_more(write),
                removed_statements=_removed(write),
            )
            for write in writes
            if write.new and is_news(write)
        ]
        deleted = {write.key: write.remote_version for write in writes if write.new is None}
        results = _by_key([item.key for item in changed], remote.write_items(changed) if changed else [])
        return results | _by_key(list(deleted), remote.delete_items(deleted) if deleted else [])

    # Folders

    def save_folders(self, changes: Sequence[FolderChange]) -> list[WriteResult[Folder]]:
        self._check_writable([change.key for change in changes if change.key])
        results: list[WriteResult[Folder]] = []
        with self._lock:
            for batch in batched(changes, self._batch_size, strict=False):
                with self._reading() as copy:
                    stored = _read_folders(copy, [])
                parents = {key: folder.current.parent for key, folder in stored.items()}
                checked: list[_Write[Folder] | WriteResult[Folder]] = []
                for change in batch:
                    entry = _check_folder(change, stored, parents)
                    checked.append(entry)
                    if isinstance(entry, _Write) and entry.new:
                        parents[entry.key] = entry.new.parent
                results += self._carry_out(checked, self._send_folders, _store_folder, _read_folders)
        return results

    def delete_folders(self, versions: Mapping[str, int]) -> list[WriteResult[Folder]]:
        self._check_writable(list(versions))
        results: list[WriteResult[Folder]] = []
        with self._lock:
            for batch in batched(versions.items(), self._batch_size, strict=False):
                with self._reading() as copy:
                    stored = _read_folders(copy, [])
                checked = [_check_delete(key, version, stored.get(key)) for key, version in batch]
                results += self._carry_out(checked, self._send_folders, _store_folder, _read_folders)
        return results

    def _send_folders(self, remote: RemoteLibrary, writes: Sequence[_Write[Folder]]) -> dict[str, RemoteResult]:
        changed = [
            RemoteFolder(key=write.key, version=write.remote_version, name=write.new.name, parent=write.new.parent)
            for write in writes
            if write.new
        ]
        deleted = {write.key: write.remote_version for write in writes if write.new is None}
        results = _by_key([folder.key for folder in changed], remote.write_folders(changed) if changed else [])
        return results | _by_key(list(deleted), remote.delete_folders(deleted) if deleted else [])

    # Files

    def can_add_files(self) -> bool:
        return self._remote is None or self._remote.can_add_files()

    def open_file(self, key: str) -> AbstractContextManager[ItemFile]:
        return self._remote.open_file(key) if self._remote else self._open_own_file(key)

    @contextmanager
    def _open_own_file(self, key: str) -> Iterator[ItemFile]:
        file = self._own_file(key)
        with self._files().read(key, file.name) as path:
            yield ItemFile(path, file.name, file.media_type)

    def _own_file(self, key: str) -> FileRecord:
        with self._reading() as copy:
            file = copy.file(key)
        if file is None:
            raise NotFound("There is no such file")
        return file

    def add_file(self, source: Path, name: str, media_type: str, parent: str | None, key: str = "") -> str:
        self._check_writable([])
        if parent is not None and not any(item.parent is None for item in self.get([parent])):
            raise NotFound("There is no item that this could belong to")
        if self._remote is None:
            return self._add_own_file(source, name, media_type, parent, key or new_key())
        key = self._remote.add_file(source, name, media_type, parent, key)
        self.refresh()
        self._note_file(key, is_new=True)
        return key

    def _add_own_file(self, source: Path, name: str, media_type: str, parent: str | None, key: str) -> str:
        name = safe_name(name, key)
        content = ItemContent(type="attachment", parent=parent, fields={"title": name, FILE_NAME: name})
        file = FileRecord(name, media_type, file_version(source), _milliseconds())
        # Storing can take long, so others can write in the meantime
        with self._files().adding(key, source, file), self._lock, self._writing() as copy:
            present = copy.items([key] if parent is None else [key, parent])
            if parent is not None and parent not in present:
                raise NotFound("There is no item that this could belong to")
            if key in present:
                raise Conflict("There is an attachment with this key already")
            version = copy.next_version()
            now = _now()
            copy.put_item(key, content, version, 0, now, now)
            copy.put_file(key, file)
            self._note(copy, key, now, is_new=True)
        self._announce(version, [key], [])
        return key

    def replace_file(self, key: str, source: Path, seen: str) -> None:
        self._check_writable([])
        if self._remote is None:
            self._replace_own_file(key, source, seen)
            return
        with self._lock:
            self._remote.replace_file(key, source, seen)
        self.refresh()
        self._note_file(key, is_new=False)

    def _replace_own_file(self, key: str, source: Path, seen: str) -> None:
        with self._lock:
            old = self._own_file(key)
            # After a return to a snapshot, the storage can have a later file than the one that is noted
            with self._files().read(key, old.name) as path:
                if file_version(path) != seen:
                    raise Conflict("Somebody else has changed the file")
            file = replace(old, md5=file_version(source), mtime=_milliseconds())
            if file.md5 == seen:
                return
            self._files().put(key, source, file)
            with self._writing() as copy:
                stored = copy.items([key])[key]
                version = copy.next_version()
                item = stored.current
                now = _now()
                copy.put_item(key, _content(item), version, stored.remote_version, item.created, now)
                copy.put_file(key, file)
                self._note(copy, key, now, is_new=False)
        self._announce(version, [key], [])

    def _note_file(self, key: str, *, is_new: bool) -> None:
        """Note who has changed the file of an attachment in the other system."""
        if not self._person:
            return
        with self._lock, self._writing() as copy:
            if key in copy.items([key]):
                self._note(copy, key, _now(), is_new=is_new)

    def _note(self, copy: Copy, key: str, time: str, *, is_new: bool) -> None:
        """Note that the user has created or changed an item."""
        if self._person:
            copy.put_contribution(key, Contribution(self._person, "created" if is_new else "modified", time))

    # The whole content

    def fill(self, folders: Sequence[Folder], items: Iterable[OriginalItem], entities: Iterable[Entity]) -> None:
        """Write the content of an empty library, see `LibraryStore.fill`."""
        with self._files().filling() as add_file, self._lock, self._writing() as copy:
            if copy.version():
                raise Conflict("The library is not empty")
            version = copy.next_version()
            known = self._fill_folders(copy, folders, version)
            now = _now()
            # Before the items, so that these are put into the search index with the names
            for entity in entities:
                copy.put_entity(entity)
            keys: set[str] = set()
            parents: set[str] = set()
            for item in items:
                key = item.content.key or ""
                if not key or key in keys:
                    raise InvalidRequest(f"The key '{key}' of an item is missing or occurs twice")
                keys.add(key)
                self._fill_item(copy, item, known, parents, version, add_file)
                self._note(copy, key, now, is_new=True)
                if item.content.parent is None:
                    parents.add(key)
            self._add_names(copy, copy.pids([]))
        self._emit(LibraryChanged(library=self._library_id, version=version, many=True, folders=True, names=True))

    def _fill_folders(self, copy: Copy, folders: Sequence[Folder], version: int) -> set[str]:
        below: dict[str | None, list[Folder]] = {}
        for folder in folders:
            below.setdefault(folder.parent, []).append(folder)
        parents: dict[str, str | None] = {}
        waiting = below.get(None, [])
        for folder in waiting:  # Grows while it is read
            if folder.key in parents:
                raise InvalidRequest(f"The key '{folder.key}' of a folder occurs twice")
            checked = _check_folder(FolderChange(key=folder.key, name=folder.name, parent=folder.parent), {}, parents)
            if isinstance(checked, WriteResult):
                raise InvalidRequest(f"{folder.name or folder.key}: {checked.message}")
            _store_folder(copy, checked, version, 0)
            parents[folder.key] = folder.parent
            waiting += below.get(folder.key, [])
        if len(parents) < len(folders):
            raise InvalidRequest("A folder is inside itself, or inside one that does not exist")
        return set(parents)

    def _fill_item(
        self,
        copy: Copy,
        item: OriginalItem,
        folders: set[str],
        parents: set[str],
        version: int,
        add_file: Callable[[str, Path, FileRecord], None],
    ) -> None:
        fields = {name: text for name, text in item.content.fields.items() if name != FILE_NAME}
        checked = self._check_item(item.content.model_copy(update={"fields": fields}), {}, folders, parents)
        name = next(iter(fields.values()), "")[:100]
        if isinstance(checked, WriteResult) or checked.new is None:
            message = checked.message if isinstance(checked, WriteResult) else ""
            raise InvalidRequest(f"{name} ({item.content.key}): {message}")
        key, content = checked.key, _content(checked.new)
        try:
            created, modified = _utc(item.created), _utc(item.modified)
        except (ValueError, OverflowError) as error:
            raise InvalidRequest(f"{name} ({key}): The dates are wrong") from error
        if item.open_file is None:
            copy.put_item(key, content, version, 0, created, modified)
            return
        if content.type != "attachment" or not is_key(key):
            raise InvalidRequest(f"{name} ({key}): This cannot have a file")
        with item.open_file() as file:
            record = FileRecord(safe_name(file.name, key), file.media_type, file_version(file.path), _milliseconds())
            add_file(key, file.path, record)
        content.fields[FILE_NAME] = record.name
        copy.put_item(key, content, version, 0, created, modified)
        copy.put_file(key, record)

    # Entities

    def save_entity(self, entity: Entity) -> None:
        with self._lock, self._writing() as copy:
            copy.put_entity(entity)
            version = copy.version()
        self._emit(LibraryChanged(library=self._library_id, version=version, names=True))

    def delete_entity(self, pid: str) -> None:
        with self._lock, self._writing() as copy:
            if not copy.delete_entity(pid):
                raise NotFound("The library does not know this identifier")
            self._add_names(copy, [pid])
            version = copy.version()
        self._emit(LibraryChanged(library=self._library_id, version=version, names=True))

    def renew_names(self, pids: Sequence[str]) -> None:
        """Take over names from the authority files.

        Args:
            pids: Those that have changed. If it is empty, all for which there is no name yet
        """
        # A name can arrive before the item that needs it is stored. The lock waits for this item
        with self._lock:
            with self._reading() as copy:
                used = copy.pids(pids)
            if not used:
                return
            with self._writing() as copy:
                changed = self._add_names(copy, used)
                version = copy.version()
        if changed:
            self._emit(LibraryChanged(library=self._library_id, version=version, names=True))

    def _add_names(self, copy: Copy, pids: Sequence[str]) -> bool:
        names = self._authorities.names(pids) if self._authorities and pids else {}
        changed = [entity.pid for entity in names.values() if copy.put_name(entity)]
        return bool(changed)

    def _equivalents(self, pids: Sequence[str]) -> list[str]:
        """The identifiers and those that authority files connect with them."""
        if not self._authorities:
            return list(pids)
        return list(dict.fromkeys(other for pid in pids for other in (pid, *self._authorities.equivalents(pid))))

    # The other system

    def refresh(self) -> None:
        if self._remote is None:
            return
        with self._lock:
            with self._reading() as copy:
                since = copy.remote_version()
            changes = self._remote.changes(since)
            with self._writing() as copy:
                items, folders = self._apply(copy, changes)
                self._add_names(copy, copy.pids_of(items))
                copy.set_remote_version(changes.version)
                version = copy.version()
        self._announce(version, items, folders)

    def _apply(self, copy: Copy, changes: RemoteChanges) -> tuple[list[str], list[str]]:
        """Store what has changed in the other system, and return the keys of the items and folders."""
        old_items = copy.items([*[item.key for item in changes.items], *changes.deleted_items])
        old_folders = _read_folders(copy, [])
        # Our own changes come back too
        items = [
            item
            for item in changes.items
            if item.key not in old_items or old_items[item.key].remote_version != item.version
        ]
        folders = [
            folder
            for folder in changes.folders
            if folder.key not in old_folders or old_folders[folder.key].remote_version != folder.version
        ]
        gone_items = [key for key in changes.deleted_items if key in old_items]
        gone_folders = [key for key in changes.deleted_folders if key in old_folders]
        if not (items or folders or gone_items or gone_folders):
            return [], []

        version = copy.next_version()
        for folder in folders:
            copy.put_folder(
                Folder(key=folder.key, version=version, name=folder.name, parent=folder.parent), folder.version
            )
        known_folders = _read_folders(copy, []).keys() - set(gone_folders)
        private = self._private()
        for item in items:
            old = old_items.get(item.key)
            knows = bool(self._remote and self._remote.keeps_statements and item.has_statements)
            content = _with_own_parts(item.content, old.current, statements=not knows) if old else item.content
            if old and knows:
                content.statements = private.restore(content.statements, old.current.statements)
            content = content.model_copy(update={"folders": sorted(known_folders & set(content.folders))})
            created = item.created or (old.current.created if old else _now())
            copy.put_item(item.key, content, version, item.version, created, item.modified or _now())
            if self._records:
                _note_remote(copy, item, created)
        if self._records:
            people = [person for item in items for person in (item.created_by, item.modified_by) if person]
            copy.rename_people({person.id: person for person in people}.values())
        deleted_items = [gone for key in gone_items for gone in copy.delete_item(key, version)]
        deleted_folders = [gone for key in gone_folders for gone in copy.delete_folder(key, version)]
        return [item.key for item in items] + deleted_items, [folder.key for folder in folders] + deleted_folders

    # Writing

    def _carry_out[T: (Item, Folder)](
        self,
        checked: Sequence[_Write[T] | WriteResult[T]],
        send: Callable[[RemoteLibrary, Sequence[_Write[T]]], dict[str, RemoteResult]],
        store: Callable[[Copy, _Write[T], int, int], list[str]],
        read: Callable[[Copy, Sequence[str]], dict[str, Stored[T]]],
    ) -> list[WriteResult[T]]:
        """Send changes to the other system, store those that it accepts, and return a result for each."""
        writes = [entry for entry in checked if isinstance(entry, _Write)]
        answers = send(self._remote, writes) if self._remote and writes else {}
        failed = {key: answer for key, answer in answers.items() if answer.status is not Status.SAVED}
        accepted = [write for write in writes if write.key not in failed]
        is_item = any(isinstance(write.new or (write.old and write.old.current), Item) for write in accepted)
        touched: list[str] = []
        with self._writing() as copy:
            version = copy.next_version() if accepted else copy.version()
            for write in accepted:
                answer = answers.get(write.key)
                touched += store(copy, write, version, answer.version if answer else write.remote_version)
                if isinstance(write.new, Item):
                    self._note(copy, write.key, write.new.modified, is_new=write.old is None)
            if is_item:
                self._add_names(copy, copy.pids_of(touched))
        if failed or any(answer.changed_others for answer in answers.values()):
            self.refresh()
        with self._reading() as copy:
            current = read(copy, [write.key for write in writes])
        if accepted:
            self._announce(version, touched if is_item else [], [] if is_item else touched)

        def result(entry: _Write[T] | WriteResult[T]) -> WriteResult[T]:
            if not isinstance(entry, _Write):
                return entry
            now = current.get(entry.key)
            answer = failed.get(entry.key)
            status = answer.status if answer else Status.SAVED
            if status is Status.CONFLICT and now is None:
                status = Status.MISSING
            messages = {Status.CONFLICT: CHANGED, Status.MISSING: DELETED}
            message = (answer.message if answer else "") or messages.get(status, "")
            return WriteResult(key=entry.key, status=status, current=now.current if now else None, message=message)

        return [result(entry) for entry in checked]

    def _announce(self, version: int, items: Sequence[str], folders: Sequence[str]) -> None:
        if items or folders:
            many = len(items) > LISTED_ITEMS
            self._emit(
                LibraryChanged(
                    library=self._library_id,
                    version=version,
                    items=() if many else tuple(items),
                    many=many,
                    folders=bool(folders),
                )
            )

    def _check_writable(self, keys: Sequence[str]) -> None:
        if not self.can_edit():
            raise Forbidden("You cannot change this library")
        if len(set(keys)) < len(keys):
            raise InvalidRequest("Each object can be changed only once at a time")

    @property
    def _batch_size(self) -> int:
        return self._remote.batch_size if self._remote else BATCH_SIZE

    @contextmanager
    def _reading(self) -> Iterator[Copy]:
        with self._database.read() as connection:
            yield Copy(connection, self._schema)

    @contextmanager
    def _writing(self) -> Iterator[Copy]:
        with self._database.write() as connection:
            # Items and folders can come before those that they belong to
            connection.execute("PRAGMA defer_foreign_keys = ON")
            yield Copy(connection, self._schema)


# Checks that are the same for items and folders


def _check_version[T: (Item, Folder)](key: str, version: int, old: Stored[T] | None) -> WriteResult[T] | None:
    if old is None:
        return WriteResult(key=key, status=Status.MISSING, message=DELETED) if version else None
    if old.current.version != version:
        return WriteResult(key=key, status=Status.CONFLICT, current=old.current, message=CHANGED)
    return None


def _check_delete[T: (Item, Folder)](key: str, version: int, old: Stored[T] | None) -> _Write[T] | WriteResult[T]:
    if old is None:
        return WriteResult(key=key, status=Status.SAVED)
    return _check_version(key, version, old) or _Write(key, old, None)


def _check_folder(
    change: FolderChange, stored: Mapping[str, Stored[Folder]], parents: Mapping[str, str | None]
) -> _Write[Folder] | WriteResult[Folder]:
    key = change.key or new_key()
    old = stored.get(key)
    problem = _check_version(key, change.version, old)
    if problem:
        return problem
    folder = old.current if old else Folder(key=key, version=0, name="")
    name = (folder.name if change.name is None else change.name).strip()
    parent = change.parent if "parent" in change.model_fields_set else folder.parent
    if not name:
        return WriteResult(key=key, status=Status.INVALID, message="The folder needs a name")
    if parent is not None and parent not in parents:
        return WriteResult(key=key, status=Status.INVALID, message="There is no such folder")
    above = parent
    while above is not None:
        if above == key:
            return WriteResult(key=key, status=Status.INVALID, message="A folder cannot be inside itself")
        above = parents[above]
    if old and (name, parent) == (folder.name, folder.parent):
        return WriteResult(key=key, status=Status.SAVED, current=folder)
    return _Write(key, old, Folder(key=key, version=0, name=name, parent=parent))


# How each kind of object is stored and read


def _store_item(copy: Copy, write: _Write[Item], version: int, remote_version: int) -> list[str]:
    if write.new is None:
        return copy.delete_item(write.key, version)
    copy.put_item(write.key, write.new, version, remote_version, write.new.created, write.new.modified)
    return [write.key]


def _note_remote(copy: Copy, item: RemoteItem, created: str) -> None:
    """Note who has created and changed an item in the other system."""
    if item.created_by:
        by = item.created_by
        copy.add_contribution(item.key, Contribution(by.id, "created", _iso(created), by.name, by.address))
    if item.modified_by:
        by, time = item.modified_by, _iso(item.modified_by_at)
        copy.add_contribution(item.key, Contribution(by.id, "modified", time, by.name, by.address))


def _removed(write: _Write[Item]) -> list[Statement]:
    """The statements that an item loses."""
    if write.old is None or write.new is None:
        return []
    return [each for each in write.old.current.statements if each not in write.new.statements]


def _read_items(copy: Copy, keys: Sequence[str]) -> dict[str, Stored[Item]]:
    return copy.items(keys)


def _store_folder(copy: Copy, write: _Write[Folder], version: int, remote_version: int) -> list[str]:
    if write.new is None:
        return copy.delete_folder(write.key, version)
    copy.put_folder(write.new.model_copy(update={"version": version}), remote_version)
    return [write.key]


def _read_folders(copy: Copy, _: Sequence[str]) -> dict[str, Stored[Folder]]:
    return {folder.current.key: folder for folder in copy.folders()}


# Helpers


def _content(item: ItemContent) -> ItemContent:
    """Only what users write, without the names that belong to identifiers."""
    return ItemContent.model_validate(item.model_dump(include=set(ItemContent.model_fields)))


def _merged[T](old: Mapping[str, T], changes: Mapping[str, T | None]) -> dict[str, T]:
    """The old entries with the changes. Empty values remove an entry."""
    return {name: value for name, value in {**old, **changes}.items() if value}


def _stripped(creator: Creator) -> Creator:
    given = None if creator.given is None else creator.given.strip()
    return creator.model_copy(update={"family": creator.family.strip(), "given": given})


def _with_own_parts(content: ItemContent, old: Item, *, statements: bool) -> ItemContent:
    """The content from another system with what only Bibliograph knows.

    These are the identifiers of those names that are printed as before, and with `statements` also the statements.
    """
    pids = {name: own for name, own in old.pids.items() if content.fields.get(name) == old.fields.get(name)}
    known: dict[tuple[str, str, str | None], list[list[str]]] = {}
    for creator in old.creators:
        known.setdefault((creator.role, creator.family, creator.given), []).append(creator.pids)
    creators = []
    for new in content.creators:
        same = known.get((new.role, new.family, new.given))
        creators.append(new.model_copy(update={"pids": same.pop(0) if same else []}))
    own: dict[str, object] = {"statements": old.statements} if statements else {}
    return content.model_copy(update={"pids": pids, "creators": creators, **own})


def _by_key(keys: Sequence[str], results: Sequence[RemoteResult]) -> dict[str, RemoteResult]:
    return dict(zip(keys, results, strict=True))


def _milliseconds() -> int:
    return int(datetime.now(UTC).timestamp() * 1000)


def _utc(text: str) -> str:
    """A time in the form of `_now`."""
    time = datetime.fromisoformat(text)
    return (time if time.tzinfo else time.replace(tzinfo=UTC)).astimezone(UTC).isoformat(timespec="seconds")


def _iso(text: str) -> str:
    """A time of another system in the form of `_now`, or an empty text if it is none."""
    try:
        return _utc(text)
    except (ValueError, OverflowError):
        return ""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
