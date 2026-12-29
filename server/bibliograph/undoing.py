"""Changes items in several libraries so that users can undo it.

Several libraries cannot be changed in one transaction. So what an item was like before is noted, and the user can take it back
unless somebody has changed the item since then.
"""

from collections.abc import Callable, Sequence

from pydantic import BaseModel, Field

from bibliograph.errors import BibliographError
from bibliograph.library_api import Creator, Item, ItemChange, LibraryContent, Statement, Status, WriteResult
from bibliograph.user_libraries import Place, UserLibraries

ATTEMPTS = 3
"""How often to try again if somebody changes an item at the same moment"""


class FormerValues(BaseModel):
    """What can be restored of the content of an item."""

    type: str
    fields: dict[str, str]
    pids: dict[str, list[str]]
    creators: list[Creator]
    tags: list[str]
    folders: list[str]

    @classmethod
    def of(cls, item: Item) -> "FormerValues":
        """The present values of an item."""
        return cls(
            type=item.type,
            fields=item.fields,
            pids=item.pids,
            creators=[Creator(**each.model_dump(exclude={"name"})) for each in item.creators],
            tags=item.tags,
            folders=item.folders,
        )


class Former(BaseModel):
    """What an item was like before. What is null was not changed."""

    library: str
    key: str
    version: int = 0
    """After the change. If it is another one now, somebody has changed the item since then"""
    values: FormerValues | None = None
    parent: str | None = None
    statements: list[Statement] | None = Field(default=None, max_length=1000)
    was_merged: bool = False
    """Whether the item went to the trash"""


def change_items(
    content: LibraryContent, keys: Sequence[str], build: Callable[[Item], ItemChange]
) -> list[WriteResult[Item]]:
    """Change items, again if somebody else changes them at the same moment, and return what has failed."""
    failed: list[WriteResult[Item]] = []
    left = list(keys)
    for _ in range(ATTEMPTS):
        changes = [build(item) for item in content.get(left)] if left else []
        results = content.save(changes) if changes else []
        conflicts = [each for each in results if each.status is Status.CONFLICT]
        failed += [each for each in results if each.status not in (Status.SAVED, Status.CONFLICT)]
        left = [each.key for each in conflicts]
        if not left:
            return failed
    return [*failed, *conflicts]


def restore_items(libraries: UserLibraries, former: Sequence[Former]) -> list[str]:
    """Undo changes, except for items that somebody has changed since then.

    Returns:
        What to call the items that stay as they are now
    """
    failed: list[str] = []
    ready: list[Former] = []
    for each in former:
        place = Place(each.library, each.key)
        try:
            item = libraries.read(place)
            can_change = libraries.can_edit(each.library)
        except BibliographError:
            failed.append(each.key)
            continue
        if can_change and item.version == each.version:
            ready.append(each)
        else:
            failed.append(_label(libraries, each.library, item))
    # The items come back first, because their notes belong to them
    for each in reversed(ready):
        content = libraries.open(each.library)
        problems = change_items(content, [each.key], lambda item, each=each: _restored(item, each))  # type: ignore[misc]
        if problems:
            failed.append(_label(libraries, each.library, libraries.read(Place(each.library, each.key))))
    return list(dict.fromkeys(failed))


def _restored(item: Item, former: Former) -> ItemChange:
    change = ItemChange(key=item.key, version=item.version, statements=former.statements)
    if former.was_merged:
        change.trashed = False
    if former.parent:
        change.parent = former.parent
    if former.values:
        values = former.values
        change.type = values.type
        change.fields = dict.fromkeys(item.fields, "") | values.fields
        empty: dict[str, list[str]] = {name: [] for name in item.pids}
        change.pids = empty | values.pids
        change.creators, change.tags, change.folders = values.creators, values.tags, values.folders
    return change


def _label(libraries: UserLibraries, library: str, item: Item) -> str:
    return libraries.describe(library, item).label or item.fields.get("title") or item.key
