"""Moves items into the trash and back, and empties it. The store keeps items in the trash like all others."""

from bibliograph.plugin_api import (
    CurrentUser,
    InvalidRequest,
    Item,
    ItemChange,
    ItemQuery,
    LibraryStore,
    Permission,
    Status,
    WriteResult,
    get,
    post,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field

ATTEMPTS = 3
"""How often to try again if somebody changes the items at the same moment"""

BATCH_SIZE = 500


class Move(BaseModel):
    """Items to move into the trash or out of it."""

    items: list[str] = Field(max_length=1000)
    trashed: bool


class TrashInfo(BaseModel):
    """How much is in the trash."""

    total: int


class Emptied(BaseModel):
    """What has happened to the items in the trash."""

    deleted: int
    kept: int
    """Those that somebody has changed or restored at the same moment, or that the other system has not deleted"""


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @get("/libraries/{library}/trash", Permission.VIEW)
    def describe_trash(self, library: str, user: CurrentUser) -> TrashInfo:
        """How many items are in the trash."""
        page = self.context.service(LibraryStore).open(library, user).find(ItemQuery(trashed=True, limit=1))
        return TrashInfo(total=page.total)

    @post("/libraries/{library}/trash", Permission.EDIT)
    def move_items(self, library: str, move: Move, user: CurrentUser) -> list[WriteResult[Item]]:
        """Move items into the trash or back.

        It can be undone, so it does not conflict with other changes, and is repeated if an item changes at the same moment.
        """
        content = self.context.service(LibraryStore).open(library, user)
        if len(set(move.items)) < len(move.items):
            raise InvalidRequest("An item is listed twice")
        results: dict[str, WriteResult[Item]] = {}
        keys = move.items
        for _ in range(ATTEMPTS):
            changes = [
                ItemChange(key=item.key, version=item.version, trashed=move.trashed) for item in content.get(keys)
            ]
            results |= {result.key: result for result in content.save(changes)}
            keys = [key for key in keys if key in results and results[key].status is Status.CONFLICT]
            if not keys:
                break
        return list(results.values())

    @post("/libraries/{library}/emptied-trash", Permission.EDIT)
    def empty_trash(self, library: str, user: CurrentUser) -> Emptied:
        """Delete everything in the trash for good."""
        content = self.context.service(LibraryStore).open(library, user)
        keys = content.find_keys(ItemQuery(trashed=True))
        deleted = 0
        for start in range(0, len(keys), BATCH_SIZE):
            # Somebody can have restored an item since then. After this moment, its version protects it
            items = [item for item in content.get(keys[start : start + BATCH_SIZE]) if item.trashed]
            results = content.delete({item.key: item.version for item in items})
            deleted += sum(result.status is Status.SAVED for result in results)
        return Emptied(deleted=deleted, kept=len(keys) - deleted)
