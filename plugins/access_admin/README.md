# Administration

The windows in which administrators manage Bibliograph. The plugin is always switched on.

## What you can do

All entries are in the menu "Admin" of the toolbar, which only administrators see:

- **General:** write a message for the login page, set when an unused session ends and how many failed logins are allowed, and decide whether new users may create libraries. Changes apply at once.
- **Users and projects:** create users, lock them out and set new passwords; put users into groups; create projects and add members and libraries to them.
- **New users who wait:** if people can create accounts themselves, for example with [Zotero](../zotero/README.md), the entry "Users and projects" shows how many wait for approval. They are at the top of the list of users, with the buttons "Approve" and "Refuse". Whoever is refused is locked out, and can be let in later.
- **Libraries:** create, rename and delete libraries, and change the settings that other plugins have for a library, for example the connection with [Zotero](../zotero/README.md).
- **Plugins:** switch plugins on and off, change their settings, and enter keys for the whole installation. Plugins that are switched off are grey in the list. The search field above it finds plugins by words in their name or description. Each plugin has a switch and three tabs: "System" with its version, its source code and the plugins that it needs or that need it and the Python and Node packages that it uses, "Settings", and "Info" with its description.

**Own libraries:** users who may create libraries have a "+" beside "My libraries" in the sidebar. Administrators allow it for each user with "May create libraries", and decide in "General" whether new users may.

**Sharing:** the menu "Library" of the toolbar has "Share …" for owners and managers of the open library. They enter the login name of another user and choose what this user may do. There are also "Rename …", "Settings …" with the settings that managers may decide about, and "Delete …" for owners. In the window "Libraries", administrators see the owner of each library, can choose another one, and can share it too.

A project gives a group of users access to several libraries. Members of a project are viewers, editors or managers. **Managers** find the projects they manage under "My projects" in the menu with their name, and can change members and libraries there. The button "Settings …" beside a library has those settings that its managers may decide about, such as [public access](../public_access/README.md).

Every user can change their own password in the window "Settings", in the tab "Password". Users who have created their account with another site set their first one there.

## Good to know

- Changes of members and roles apply at once. Names and other texts are saved with the button "Save".
- Switching off a plugin also switches off those that need it, after a question. They return when you switch it on again. If a plugin needs others that are off, you can switch on all of them together.
- A setting of a plugin or a library has the button "Reset" if somebody has changed it. After "Save", it has its default again, also if a later version changes the default. For plugins, "Reset all" below the settings does this for all of them, except passwords, keys and lists.
- Lists in the settings of a plugin, such as the [library catalogues](../library_catalogs/README.md), have no button "Save": each change applies at once. After removing an entry, "Undo" brings it back until the next change.
- Users are locked out, not deleted, because other data can refer to them.
- Administrators can open a library only if it is shared with them, or through a project. If they share it with themselves, the owner sees them in the list.
- Several libraries can have the same name, for example of different owners. The list shows the owner too.
- Deleting a library cannot be undone, so you have to enter its ID, or as its owner its name. Deleting a project keeps its libraries.
- Groups do not give access to anything yet.
