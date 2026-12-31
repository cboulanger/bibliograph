"""Routes for the folders of libraries. The store keeps them together with the items."""

from bibliograph.plugin_api import (
    AddressPart,
    AddressParts,
    CurrentUser,
    Folder,
    FolderChange,
    InvalidRequest,
    Item,
    ItemChange,
    ItemQuery,
    LibraryContent,
    LibraryStore,
    Permission,
    Status,
    User,
    WriteResult,
    get,
    post,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field

ATTEMPTS = 3
"""How often to try again if somebody changes the items at the same moment"""


class Membership(BaseModel):
    """Items to put into folders or to take out of them."""

    items: list[str] = Field(max_length=1000)
    add: list[str] = []
    remove: list[str] = []


class Counts(BaseModel):
    """How many items there are, without the trash."""

    total: int
    folders: dict[str, int]
    """By the keys of the folders, without those that are empty. Items in the folders below do not count"""


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @provides(AddressParts)
    def address_parts(self) -> AddressParts:
        """What the address of the page can tell."""
        return AddressParts(
            [
                AddressPart(id="project", labels={"en": "Project", "de": "Projekt"}),
                AddressPart(id="folder", labels={"en": "Folder", "de": "Ordner"}, needs=["library"]),
            ]
        )

    def _open(self, library: str, user: User) -> LibraryContent:
        return self.context.service(LibraryStore).open(library, user)

    @get("/libraries/{library}/folders", Permission.VISIT)
    def list_folders(self, library: str, user: CurrentUser) -> list[Folder]:
        """All folders of a library, sorted by name. `parent` contains the key of the folder above."""
        return self._open(library, user).folders()

    @get("/libraries/{library}/counts", Permission.VISIT)
    def count_items(self, library: str, user: CurrentUser) -> Counts:
        """How many items the library and its folders have."""
        content = self._open(library, user)
        return Counts(total=content.find(ItemQuery(limit=1)).total, folders=content.count_by_folder())

    @post("/libraries/{library}/folders", Permission.EDIT)
    def save_folders(self, library: str, changes: list[FolderChange], user: CurrentUser) -> list[WriteResult[Folder]]:
        """Create, rename and move folders. There is a result for each, in the same order."""
        return self._open(library, user).save_folders(changes)

    @post("/libraries/{library}/deleted-folders", Permission.EDIT)
    def delete_folders(self, library: str, versions: dict[str, int], user: CurrentUser) -> list[WriteResult[Folder]]:
        """Delete folders and those in them. The items stay in the library. The body has the versions by the keys."""
        return self._open(library, user).delete_folders(versions)

    @post("/libraries/{library}/membership", Permission.EDIT)
    def change_membership(self, library: str, membership: Membership, user: CurrentUser) -> list[WriteResult[Item]]:
        """Put items into folders and take them out of others.

        This cannot conflict with other changes of the items, so it is repeated if an item changes at the same moment.
        """
        content = self._open(library, user)
        add, remove = set(membership.add), set(membership.remove)
        if len(set(membership.items)) < len(membership.items):
            raise InvalidRequest("An item is listed twice")
        results: dict[str, WriteResult[Item]] = {}
        keys = membership.items
        for _ in range(ATTEMPTS):
            changes = [
                ItemChange(key=item.key, version=item.version, folders=sorted((set(item.folders) | add) - remove))
                for item in content.get(keys)
            ]
            results |= {result.key: result for result in content.save(changes)}
            keys = [key for key in keys if key in results and results[key].status is Status.CONFLICT]
            if not keys:
                break
        return list(results.values())
