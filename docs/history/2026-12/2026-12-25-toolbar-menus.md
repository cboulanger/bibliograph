# Menus for the user, the library and administrators

The toolbar had "Log out" and the name of the user at the left, and one menu "Setup" for everything from the settings of a user to the administration. It now has menus by purpose, after the model of PDF-TEI-Editor, at Christian's request. How to use them: [Where things belong](../../development/plugin-development.md#where-things-belong).

## What was built

- **The user at the right end,** with a menu: "My projects" for managers of projects, "Settings" and "Log out".
- **"Admin" beside it,** only for administrators, with the sections "Users and access", "System" and "Data".
- **The name of the open library** has a menu for what concerns this library: backups, and the synchronization with Zotero.
- **Extension points** `userMenu`, `adminMenu` and `libraryMenu` of the core replace `setup`. Contributions to the first two name a section.
- **The window "Administration" became three:** "Users and projects", "Plugins" and "Libraries", each with an entry in "Admin".

## Decisions

- **Backups and synchronization are in the menu of the library.** They belong to one library, and people who are not administrators use them, so neither "Admin" nor the menu of the user fits.
- **Managers of projects find these in their own menu,** because "Admin" is for administrators only. It opens the window "Users and projects" without the other tabs, so the window has the object ID of the entry in "Admin".
- **The core defines the sections,** and refuses unknown ones, so that a typing error is noticed. PDF-TEI-Editor opens a new section instead.
- **Plugins hide entries, the menu does the rest.** Headings, lines, and the menus themselves follow the visibility of the entries. The menu "Admin" also checks the user, so a plugin cannot show it to others by mistake.
- **"Log out" is a contribution of the core** to `userMenu`, so that there is only one way to fill the menu.
- **Tabs of the window "Settings"** needed nothing new: plugins add them with the extension point `sections` of `preferences`, which exists since phase 4.
- **The version of the plugin API stays 1,** because there was no release yet.
