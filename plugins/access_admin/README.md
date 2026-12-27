# Administration

The windows in which administrators manage Bibliograph. The plugin is always switched on.

## What you can do

All entries are in the menu "Admin" of the toolbar, which only administrators see:

- **General:** write a message for the login page, and set when an unused session ends and how many failed logins are allowed. Changes apply at once.
- **Users and projects:** create users, lock them out and set new passwords; put users into groups; create projects and add members and libraries to them.
- **Libraries:** create, rename and delete libraries, and change the settings that other plugins have for a library, for example the connection with [Zotero](../zotero/README.md).
- **Plugins:** switch plugins on and off, change their settings, and enter keys for the whole installation. Plugins that are switched off are grey in the list. The search field above it finds plugins by words in their name or description.

A user reaches a library through a project. Members of a project are viewers, editors or managers. **Managers** find the projects they manage under "My projects" in the menu with their name, and can change members and libraries there.

Every user can change their own password in the window "Settings", in the tab "Password".

## Good to know

- Changes of members and roles apply at once. Names and other texts are saved with the button "Save".
- A setting of a plugin or a library has the button "Reset" if somebody has changed it. After "Save", it has its default again, also if a later version changes the default.
- Lists in the settings of a plugin, such as the [library catalogues](../library_catalogs/README.md), have no button "Save": each change applies at once. After removing an entry, "Undo" brings it back until the next change.
- Users are locked out, not deleted, because other data can refer to them.
- Deleting a library cannot be undone, so you have to enter its ID. Deleting a project keeps its libraries.
- Groups do not give access to anything yet.
