# Projects, libraries and folders in one panel

The sidebar showed the folders of the open library, and a button "Libraries" opened a window to choose another one. At Christian's request, the sidebar now has the whole hierarchy: project, library, folders. How plugins use it: [Working with table, editor and folders](../../development/plugin-development.md#working-with-table-editor-and-folders).

## What was built

- **A panel for each project** of the user. A click on its header shows or hides the content. A small button in the header closes all libraries and folders of the project.
- **A tree in each panel** with the libraries of the project and their folders. A click on a library opens it and shows all its items. The symbol beside a library shows its folders without opening it.
- **The button "Libraries" and its window are gone.** The entry "Libraries" in the menu "Admin", where administrators create and configure libraries, is something else and stays.
- **Server:** the session contains the projects of the user, `Access.projects_of()`. The core has them in the state `projects`.

## Decisions

- **The library takes the place of "All items".** A click on it ends a search or leaves a folder. A folder that is dropped on it moves to the top.
- **A library that is in several projects appears in each of them.** Its name is bold in all of them, because it is the same library, but only the project in which the user has clicked shows the selection. Rights do not depend on the project: the highest one counts, as before.
- **Folders of other libraries are loaded when the user asks for them,** and stay up to date afterwards. The numbers of their items are therefore missing until then. Asking for all at the start would be slow with many libraries, or with those of other systems.
- **Trash and saved searches appear only below the open library.** Their plugins know only this one.
- **Items and folders can be dropped only within the open library.** The clipboard copies items to other libraries. Since 2026-12-27, items can also be [dragged there](2026-12-27-copy-by-dragging.md).
- **One scroll bar for all projects,** instead of one for each panel, so that small panels leave no gaps and large ones are not cut.
- **Projects without libraries are shown,** with a hint, so that managers see that something is missing.
- **What the user closes stays closed,** also if somebody changes the library. It opens again if the user goes to another place in the tree.
- **The name of the open library in the toolbar stays,** with the menu for backups and synchronization with Zotero.

## Not included

- The program does not remember which panels and libraries are open.
- Projects have no menu of their own. Managers change them in "My projects".
