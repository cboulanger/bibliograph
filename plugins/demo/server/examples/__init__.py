"""The content of the example libraries. The publications exist, the notes and duplicates are made up."""

from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path

from bibliograph.plugin_api import (
    Conflict,
    Folder,
    ItemChange,
    ItemFile,
    LibraryContent,
    LibraryStore,
    OriginalItem,
    Status,
    new_key,
)
from pydantic import BaseModel

DIRECTORY = Path(__file__).parent
CREATED = "2026-12-31T12:00:00Z"


class ExampleFile(BaseModel):
    """A PDF in this directory that is attached to an item."""

    key: str
    parent: str
    name: str


class ExampleFolder(BaseModel):
    """A folder of an example library."""

    key: str
    name: str


class Example(BaseModel):
    """The content of one library. Keys never change, because the chapters of the tour name them."""

    name: str
    folders: list[ExampleFolder]
    items: list[ItemChange]
    files: list[ExampleFile]


def read_examples() -> tuple[Example, Example]:
    """The main library and the smaller one."""
    main, second = (
        Example.model_validate_json((DIRECTORY / f"{name}.json").read_text(encoding="utf-8"))
        for name in ("living-law", "seminar-reader")
    )
    return main, second


def new_id(name: str) -> str:
    """An ID for a new library. A library never gets the ID of one that was deleted."""
    return f"{name.lower().replace(' ', '-')}-{new_key().lower()}"


def fill(store: LibraryStore, library: str, example: Example) -> None:
    """Write an example into an empty library."""
    folders = [Folder(key=folder.key, version=0, name=folder.name) for folder in example.folders]
    items = [OriginalItem(item, CREATED, CREATED) for item in example.items]
    for file in example.files:
        content = ItemChange(key=file.key, type="attachment", parent=file.parent, fields={"title": file.name})
        items.append(OriginalItem(content, CREATED, CREATED, _opener(file)))
    store.fill(library, folders, items)


def restore(content: LibraryContent, example: Example, keys: Sequence[str]) -> None:
    """Give items their original content back, also if they were deleted. Unknown keys are ignored.

    Raises:
        Conflict: If somebody changes the items at the same moment
    """
    wanted = [item for item in example.items if item.key in keys]
    present = {item.key: item for item in content.get([item.key for item in wanted if item.key])}
    folders = {folder.key for folder in content.folders()}
    changes = []
    for original in wanted:
        now = present.get(original.key or "")
        removed = {name: "" for name in now.fields if name not in original.fields} if now else {}
        changes.append(
            ItemChange(
                key=original.key,
                version=now.version if now else 0,
                type=original.type,
                parent=original.parent,
                fields=removed | original.fields,
                pids={name: [] for name in now.pids} if now else {},
                creators=original.creators or [],
                tags=original.tags or [],
                folders=[key for key in original.folders or [] if key in folders],
                statements=original.statements or [],
                trashed=False,
            )
        )
    failed = [result.message for result in content.save(changes) if result.status is not Status.SAVED]
    if failed:
        raise Conflict(f"The example items could not be restored. {failed[0]}")


def _opener(file: ExampleFile) -> Callable[[], AbstractContextManager[ItemFile]]:
    @contextmanager
    def open_file() -> Iterator[ItemFile]:
        yield ItemFile(DIRECTORY / file.name, file.name, "application/pdf")

    return open_file
