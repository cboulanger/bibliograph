"""Libraries with a local copy. The store reads and writes the copy, and the service synchronizes it."""

from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path

from bibliograph.plugin_api import (
    ItemFile,
    NotFound,
    RemoteChanges,
    RemoteFolder,
    RemoteItem,
    RemoteLibrary,
    RemoteResult,
    Schema,
    Status,
)
from zotero_replica import Data, Files, Kind, ObjectChanged, Replica, Stored, Writer

from .convert import from_content, is_shown, shown_folders, to_content
from .errors import translated
from .service import AFTER_CHANGE, Connection, Service

SAVED_CONFLICT = RemoteResult(status=Status.CONFLICT)


class SyncedLibrary(RemoteLibrary):
    """The local copy as the store sees it. The versions are the sequence numbers of the copy."""

    batch_size = 500

    def __init__(
        self, library_id: str, service: Service, connection: Connection, schema: Schema, *, in_background: bool
    ):
        """
        Args:
            library_id: ID of the library
            service: Synchronizes the copy
            connection: The connection of the library
            schema: Types and fields
            in_background: Whether the service itself asks, which must not start another synchronization
        """
        assert connection.replica
        self._library_id = library_id
        self._service = service
        self._connection = connection
        self._replica: Replica = connection.replica
        self._schema = schema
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
        return RemoteChanges(
            version=changes.sequence,
            items=[
                RemoteItem(
                    key=item.key,
                    version=item.sequence,
                    content=to_content(item.data, self._schema),
                    created=str(item.data.get("dateAdded", "")),
                    modified=str(item.data.get("dateModified", "")),
                )
                for item in items
            ],
            folders=[_folder(each) for each in visible.values()],
            deleted_items=changes.deleted[Kind.ITEM],
            deleted_folders=[*changes.deleted[Kind.COLLECTION], *hidden],
        )

    def _folders(self) -> tuple[dict[str, Stored], list[str]]:
        """The folders that Bibliograph shows, and the keys of the others."""
        folders = {each.key: each for each in self._replica.all(Kind.COLLECTION)}
        shown = shown_folders([each.data for each in folders.values()])
        return {key: folders[key] for key in shown}, sorted(folders.keys() - shown)

    # Writing

    def write_items(self, items: Sequence[RemoteItem]) -> list[RemoteResult]:
        """Change items in the copy."""
        visible, _ = self._folders()

        def build(change: RemoteItem, present: Data | None) -> Data:
            return from_content(present, change.content, self._schema, visible)

        return self._write(Kind.ITEM, items, build)

    def write_folders(self, folders: Sequence[RemoteFolder]) -> list[RemoteResult]:
        """Change folders in the copy."""

        def build(change: RemoteFolder, present: Data | None) -> Data:
            return {**(present or {}), "name": change.name, "parentCollection": change.parent or False}

        return self._write(Kind.COLLECTION, folders, build)

    def delete_items(self, versions: Mapping[str, int]) -> list[RemoteResult]:
        """Delete items with their children in the copy."""
        return self._delete(Kind.ITEM, versions)

    def delete_folders(self, versions: Mapping[str, int]) -> list[RemoteResult]:
        """Delete folders in the copy."""
        return self._delete(Kind.COLLECTION, versions)

    def _write[T: (RemoteItem, RemoteFolder)](
        self, kind: Kind, changes: Sequence[T], build: "_Build[T]"
    ) -> list[RemoteResult]:
        results = []
        with self._writing() as writer:
            for change in changes:
                present = writer.get(kind, change.key)
                if present is None and change.version:
                    results.append(RemoteResult(status=Status.MISSING))
                    continue
                data = {**build(change, present.data if present else None), "key": change.key}
                try:
                    stored = writer.put(kind, data, change.version)
                except ObjectChanged:
                    results.append(SAVED_CONFLICT)
                else:
                    results.append(RemoteResult(status=Status.SAVED, version=stored.sequence))
        return results

    def _delete(self, kind: Kind, versions: Mapping[str, int]) -> list[RemoteResult]:
        results = []
        with self._writing() as writer:
            for key, version in versions.items():
                try:
                    writer.delete(kind, key, version)
                except ObjectChanged:
                    results.append(SAVED_CONFLICT)
                else:
                    results.append(RemoteResult(status=Status.SAVED, version=writer.sequence()))
        return results

    @contextmanager
    def _writing(self) -> Iterator[Writer]:
        with translated(), self._replica.writing() as writer:
            yield writer
        self._service.request(self._library_id, AFTER_CHANGE)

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

    def add_file(self, source: Path, name: str, media_type: str, parent: str) -> str:
        """Store a file, and create the attachment."""
        with translated():
            stored = self._files().add(source, name, media_type, parent)
        self._service.request(self._library_id, AFTER_CHANGE)
        return stored.key

    def _files(self) -> Files:
        if self._connection.files is None:
            raise NotFound("The files of this library are only in Zotero. An administrator can change that")
        return self._connection.files


type _Build[T] = Callable[[T, Data | None], Data]


def _folder(stored: Stored) -> RemoteFolder:
    parent = stored.data.get("parentCollection")
    return RemoteFolder(
        key=stored.key,
        version=stored.sequence,
        name=str(stored.data.get("name", "")),
        parent=parent if isinstance(parent, str) and parent else None,
    )
