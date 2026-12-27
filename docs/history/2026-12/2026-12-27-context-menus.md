# Context menus

Libraries, folders and items have a context menu. The buttons to reload are gone.

## What was built

- **Items and folders:** a right click shows the menu that the button with the gear below the table or the sidebar opens.
- **Libraries:** a right click shows the menu that is under the name of the library in the toolbar. It has the new entry "Info".
- **The window "Info"** tells users the type of the library, its page on the web, its projects, what they may do, the number of items, and whether files and links of names are possible.

## Decisions

- **One menu, two ways to open it.** The context menu is the same object as the menu of the button, so the two cannot differ, and plugins contribute to `itemMenu`, `menu` and `libraryMenu` as before.
- **A right click first selects the item, or opens the folder or library.** All commands concern the present state. A command for something that is not open would need another interface for all plugins, and the user would not see what it changes. If the item belongs to the selection already, the selection stays.
- **The trash and saved searches** have the menu of the folders, because it contains the entries for them.
- **The menu also opens below the last item,** for example to paste into an empty folder.
- **"Info" belongs to `references`,** which knows the types of libraries. Everybody who can see a library can read it. Providers can name a page about the library with `web_page()`. For Zotero, only groups have one: the address of a user's library contains the name of the user, which Bibliograph does not know.
- **No buttons to reload,** neither below the table and the sidebar nor in the editor, because changes arrive by themselves. "Reload" was also the way to ask another system again after an error. Now a click on the message below the table does it.

## Not included

- Creating and deleting folders and items stays with the buttons beside the gear, as the menus have the same content.
- A long tap does not open the menus. The buttons do the same there.
