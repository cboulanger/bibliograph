# Pages of the editor in windows of their own

Christian asked for a button in the footer of the editor that moves the present page, such as "Notes", to a browser window. Closing that window brings the page back, as with [windows that can leave the main window](2026-12-25-detachable-windows.md).

## Decisions

- **The button is part of the button that shows the page,** and appears only while the page is shown. `PageButton` of `references` contains both.
- **All pages have it,** also those of other plugins. They need no change, because the page stays the same widget with the same object ID.
- **The page moves, it is not copied.** Another page takes its place: the one that was shown before, or the first one. Several pages can be in windows. If all are, the editor tells so.
- **The window follows the selection in the table,** with the title of the item in its caption. This differs from a single note or attachment in a window, which stays when another item is selected.
- **The name of the page stays in the footer.** A click on it brings the window to the front, as `open()` does in the mixin `MDetachable`. The page returns only when the window is closed.
- **No `MDetachable`.** The mixin belongs to `qx.ui.window.Window`, and changes its methods. The editor uses `NativeWindow` directly.
- **Messages of the editor,** for example that a change was not saved, also appear in the windows, because the user may not see the main window.
- **What the user is writing is saved when the window is closed.** Browsers do not tell a field that the user has left it in this case.
- **Windows that a page opens,** for relations, links of names and text recognition, appear where the user is working. `context.dialogs.place(window)` is new in the plugin API for this.
- **The windows are closed** when the user logs out, or when the page does not exist in another library.

## Limits

- Which pages are in windows is not remembered, because browsers allow new windows only after a click.
- A question in the window of a page does not block the main window. If the user selects another item meanwhile, the change is refused with a message.
- Items cannot be dragged from the table to a page in another browser window.
