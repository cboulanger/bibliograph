"""What the page "Duplicates" of the editor shows: items that describe the same publication, in all libraries of the user."""

from typing import Annotated

from bibliograph.plugin_api import (
    CurrentUser,
    LibraryStore,
    Permission,
    PublicationIndexes,
    User,
    get,
    post,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field

from .finding import Duplicates, Finder, mark
from .libraries import Libraries, Place

MAX_MARKED = 100


class ItemPlace(BaseModel):
    """An item in one of the libraries."""

    library: str
    key: str


class Difference(BaseModel):
    """What a user has decided about items that look the same as another one."""

    items: Annotated[list[ItemPlace], Field(min_length=1, max_length=MAX_MARKED)]
    are_different: bool
    """False: take back that they are not the same"""


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @get("/libraries/{library}/items/{key}/duplicates", Permission.VIEW)
    def list_duplicates(self, library: str, key: str, user: CurrentUser) -> Duplicates:
        """The items that could describe the same publication, in the libraries that the user can open."""
        return Finder(self._libraries(user, library), self.context.service(PublicationIndexes)).find(library, key)

    # The relation can be noted in the other library, so the rights are checked for each of them
    @post("/libraries/{library}/items/{key}/difference", Permission.VIEW, status_code=204)
    def mark_difference(self, library: str, key: str, difference: Difference, user: CurrentUser) -> None:
        """Note that items are not the same as this one, or take it back."""
        others = [Place(each.library, each.key) for each in difference.items]
        start = Place(library, key)
        mark(self._libraries(user, library), start, others, are_different=difference.are_different)

    def _libraries(self, user: User, library: str) -> Libraries:
        """What the user can open, without the libraries that plugins keep for themselves, unless one of them is open."""
        hidden = {each.id for each in self.context.libraries.list() if each.admin_only and each.id != library}
        accesses = [each for each in self.context.access.libraries(user) if each.id not in hidden]
        return Libraries(self.context.service(LibraryStore), accesses, user)
