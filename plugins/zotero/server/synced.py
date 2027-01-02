"""Libraries with a local copy. The store reads and writes the copy, and the service synchronizes it."""

from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path

from bibliograph.plugin_api import (
    InvalidRequest,
    ItemFile,
    NotFound,
    ObjectKind,
    RemoteChanges,
    RemoteFolder,
    RemoteItem,
    RemoteLibrary,
    RemoteResult,
    Schema,
    Statement,
    Status,
)
from zotero_replica import Authorship, Data, Files, Kind, ObjectChanged, Replica, Stored, Writer

from .convert import from_content, is_shown, shown_folders, title_of, to_content
from .errors import translated
from .people import person_of
from .relations import MARK, Plan, Translator, is_relations_note
from .service import Connection, Service


class SyncedLibrary(RemoteLibrary):
    """The local copy as the store sees it. The versions are the sequence numbers of the copy."""

    batch_size = 500
    keeps_statements = True

    def __init__(
        self,
        library_id: str,
        service: Service,
        connection: Connection,
        schema: Schema,
        translator: Translator,
        *,
        in_background: bool,
    ):
        """
        Args:
            library_id: ID of the library
            service: Synchronizes the copy
            connection: The connection of the library
            schema: Types and fields
            translator: Translates statements
            in_background: Whether the service itself asks, which must not start another synchronization
        """
        assert connection.replica
        self._library_id = library_id
        self._service = service
        self._connection = connection
        self._replica: Replica = connection.replica
        self._schema = schema
        self._translator = translator
        self._in_background = in_background

    def can_edit(self) -> bool:
        """Whether the key may write."""
        return self._connection.can_edit

    # Reading

    def changes(self, since: int) -> RemoteChanges:
        """What is new in the copy. The rest arrives later, when the synchronization has finished."""
        if not self._in_background:
            self._service.request_if_old(self._library_id)
        changes = self._replica.changes(since)
        # Zotero can put folders into the trash. Here they are gone, until somebody restores them in Zotero. Then the folders
        # below them have not changed, so all are listed. The store ignores those that it has already
        visible, hidden = self._folders()
        items = [item for item in changes.changed[Kind.ITEM] if is_shown(item.data)]
        notes = self._replica.children_of([item.key for item in items], MARK)
        # Somebody can have added the tag to a note that was shown before
        parts = [item.key for item in changes.changed[Kind.ITEM] if is_relations_note(item.data)]
        authorships = self._replica.authorships([item.key for item in items])
        return RemoteChanges(
            version=changes.sequence,
            items=[
                self._item(item, notes.get(item.key, ()), authorships.get(item.key, Authorship())) for item in items
            ],
            folders=[_folder(each) for each in visible.values()],
            deleted_items=[*changes.deleted[Kind.ITEM], *parts],
            deleted_folders=[*changes.deleted[Kind.COLLECTION], *hidden],
        )

    def _item(self, item: Stored, notes: Sequence[Stored], authorship: Authorship) -> RemoteItem:
        content = to_content(item.data, self._schema)
        relations = self._translator.read(item.data, _relations_notes(notes))
        content.statements = relations.statements
        return RemoteItem(
            key=item.key,
            version=item.sequence,
            content=content,
            has_statements=relations.is_known,
            created=str(item.data.get("dateAdded", "")),
            modified=str(item.data.get("dateModified", "")),
            created_by=person_of(authorship.creator),
            modified_by=person_of(authorship.editor),
            modified_by_at=authorship.edited,
        )

    def _folders(self) -> tuple[dict[str, Stored], list[str]]:
        """The folders that Bibliograph shows, and the keys of the others."""
        folders = {each.key: each for each in self._replica.all(Kind.COLLECTION)}
        shown = shown_folders([each.data for each in folders.values()])
        return {key: folders[key] for key in shown}, sorted(folders.keys() - shown)

    # Writing

    def write_items(self, items: Sequence[RemoteItem]) -> list[RemoteResult]:
        """Change items in the copy, with their notes for statements and the items that they are related to."""
        visible, _ = self._folders()
        plans: dict[str, Plan] = {}

        def build(writer: Writer, change: RemoteItem, present: Data | None) -> Data:
            data = {**from_content(present, change.content, self._schema, visible), "key": change.key}
            if change.has_statements:
                notes = _relations_notes(writer.children_of([change.key], MARK).get(change.key, ()))
                titles = self._titles(writer, change.content.statements)
                plan = self._translator.plan(data, notes, change.content.statements, titles, change.removed_statements)
                if plan.relations is not None:
                    data["relations"] = plan.relations
                plans[change.key] = plan
            return data

        with self._writing() as writer:
            results = self._write(writer, Kind.ITEM, items, build)
            others: set[str] = set()
            for item, result in zip(items, results, strict=True):
                if result.status is Status.SAVED and item.key in plans:
                    others |= self._carry_out(writer, item.key, plans[item.key])
            # Whatever has changed in this transaction has the same number now
            stored = writer.get_many(Kind.ITEM, [item.key for item in items])
            for item, result in zip(items, results, strict=True):
                if result.status is Status.SAVED:
                    # The store has to read those again to which another one was related at the same time
                    result.version = stored[item.key].sequence - (item.key in others)
                    result.changed_others = bool(others)
        return results

    def _carry_out(self, writer: Writer, key: str, plan: Plan) -> set[str]:
        """Write the notes and the other ends of relations, and return the keys of the items there."""
        for note in plan.notes:
            writer.put(Kind.ITEM, note)
        others = writer.get_many(Kind.ITEM, plan.added | plan.removed)
        for other in others.values():
            writer.put(Kind.ITEM, self._translator.related_back(other.data, key, is_related=other.key in plan.added))
        return set(others)

    def _titles(self, writer: Writer, statements: Sequence[Statement]) -> dict[str, str]:
        """The titles of the items in this library that statements mention, by their keys."""
        entries = [entry for each in statements for entry in (each, *each.qualifiers)]
        keys = {entry.object for entry in entries if entry.kind is ObjectKind.ITEM}
        return {key: title_of(each.data, self._schema) for key, each in writer.get_many(Kind.ITEM, keys).items()}

    def write_folders(self, folders: Sequence[RemoteFolder]) -> list[RemoteResult]:
        """Change folders in the copy."""

        def build(writer: Writer, change: RemoteFolder, present: Data | None) -> Data:
            return {**(present or {}), "name": change.name, "parentCollection": change.parent or False}

        with self._writing() as writer:
            return self._write(writer, Kind.COLLECTION, folders, build)

    def delete_items(self, versions: Mapping[str, int]) -> list[RemoteResult]:
        """Delete items with their children in the copy."""
        return self._delete(Kind.ITEM, versions)

    def delete_folders(self, versions: Mapping[str, int]) -> list[RemoteResult]:
        """Delete folders in the copy."""
        return self._delete(Kind.COLLECTION, versions)

    @staticmethod
    def _write[T: (RemoteItem, RemoteFolder)](
        writer: Writer, kind: Kind, changes: Sequence[T], build: "_Build[T]"
    ) -> list[RemoteResult]:
        results = []
        for change in changes:
            present = writer.get(kind, change.key)
            if present is None and change.version:
                results.append(RemoteResult(status=Status.MISSING))
                continue
            if change.version != (present.sequence if present else 0):
                results.append(RemoteResult(status=Status.CONFLICT))
                continue
            try:
                data = {**build(writer, change, present.data if present else None), "key": change.key}
            except InvalidRequest as error:
                results.append(RemoteResult(status=Status.REFUSED, message=error.message))
                continue
            results.append(RemoteResult(status=Status.SAVED, version=writer.put(kind, data).sequence))
        return results

    def _delete(self, kind: Kind, versions: Mapping[str, int]) -> list[RemoteResult]:
        results = []
        with self._writing() as writer:
            for key, version in versions.items():
                try:
                    writer.delete(kind, key, version)
                except ObjectChanged:
                    results.append(RemoteResult(status=Status.CONFLICT))
                else:
                    results.append(RemoteResult(status=Status.SAVED, version=writer.sequence()))
        return results

    @contextmanager
    def _writing(self) -> Iterator[Writer]:
        with translated(), self._replica.writing() as writer:
            yield writer
        self._service.changed(self._library_id)

    # Files

    def can_add_files(self) -> bool:
        """Whether files are stored. Those for groups can be switched off in Zotero, which the synchronization notices."""
        return self._connection.files is not None and self.can_edit()

    @contextmanager
    def open_file(self, key: str) -> Iterator[ItemFile]:
        """The file from the storage, or from Zotero."""
        files = self._files()
        # The connection is needed only if the storage does not have the file, and opening one costs nothing
        with translated(), self._connection.remote() as remote, files.open(key, lambda: remote) as file:
            yield ItemFile(file.path, file.name, file.content_type)

    def add_file(self, source: Path, name: str, media_type: str, parent: str | None, key: str = "") -> str:
        """Store a file, and create the attachment."""
        with translated():
            stored = self._files().add(source, name, media_type, parent, key)
        self._service.changed(self._library_id)
        return stored.key

    def replace_file(self, key: str, source: Path, seen: str) -> None:
        """Change a file in the storage. The next synchronization sends it to Zotero."""
        with translated(), self._connection.remote() as remote:
            self._files().replace(key, source, seen, lambda: remote)
        self._service.changed(self._library_id)

    def _files(self) -> Files:
        if self._connection.files is None:
            raise NotFound("The files of this library are only in Zotero. An administrator can change that")
        return self._connection.files


type _Build[T] = Callable[[Writer, T, Data | None], Data]


def _relations_notes(children: Sequence[Stored]) -> list[Data]:
    return [child.data for child in children if is_relations_note(child.data)]


def _folder(stored: Stored) -> RemoteFolder:
    parent = stored.data.get("parentCollection")
    return RemoteFolder(
        key=stored.key,
        version=stored.sequence,
        name=str(stored.data.get("name", "")),
        parent=parent if isinstance(parent, str) and parent else None,
    )
