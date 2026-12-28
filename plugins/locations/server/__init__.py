"""What the page "Locations" of the editor shows: the folders of an item, and the same item in other libraries."""

from bibliograph.plugin_api import CurrentUser, LibraryStore, Permission, get
from bibliograph.plugin_api import Plugin as BasePlugin

from .finding import Finder, Locations


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @get("/libraries/{library}/items/{key}/locations", Permission.VIEW)
    def list_locations(self, library: str, key: str, user: CurrentUser) -> Locations:
        """The folders of the item, and of all items that are the same, in the libraries that the user can open."""
        store = self.context.service(LibraryStore)
        return Finder(store, self.context.access.libraries(user), user).find(library, key)
