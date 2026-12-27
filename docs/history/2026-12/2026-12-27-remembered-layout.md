# Remembered sizes of panes and columns

Bibliograph forgot the sizes of panes and the columns of tables with every reload. PDF-TEI-Editor remembers such things in the browser. A comparison of the settings of both applications showed this gap, and Christian asked to close it.

## What was built

- **Extension point `layout` of the plugin `preferences`:** plugins contribute split panes and tables, and the plugin remembers them. How to use it: [Settings of the user](../../development/plugin-development.md#settings-of-the-user).
- **What is remembered:** the width of the sidebar, the heights of table and editor, and the order, widths and visibility of the columns in the table of items, in the results from all libraries and in those from other services.

## Decisions

- **On the server, for each user,** not in the browser as in PDF-TEI-Editor. The store exists already, and two users of one browser do not get each other's layout. The window shows the original sizes for a moment, until the values are loaded.
- **Proportions instead of pixels,** so that a layout from a large screen fits on a small one. Only columns with a fixed width, such as the year, are stored in pixels.
- **Columns always fill the table.** If the user makes one wider, the others become narrower at once. Before, the table received a horizontal scroll bar, and the widths were lost when the window changed its size.
- **Stored values are applied once,** when the widget appears. A change in one browser window moves nothing in another one that is open.
- **"Reset column widths"** in the menu of the table returns to the original widths, not to those that are stored.
- **The original sizes return when the user logs out,** because the split pane of the main window belongs to the core and stays for the next user.
- **`references`, `search` and `sources` require `preferences`.** Contributions to a plugin that is only optional are not possible, and `preferences` always runs.

## Not included

- The positions and sizes of windows.
- Settings of the core, defaults for all users and a reset for settings. There is a separate spec for these.
