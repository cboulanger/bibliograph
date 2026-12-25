# The type of a new library

The window "Libraries" asked for the type of a new library last, after its name and ID, in a dialog with one button for each type. Christian did not find it there. Now the button "New" is a menu with the registered types.

## Decisions

- **The menu exists only if there is a choice.** Without a plugin that provides a `LibraryProvider`, "New …" is a normal button and creates a library of Bibliograph itself.
- **The two buttons have object IDs of their own,** `add` and `add-menu`, and only one is visible. A `qx.ui.form.MenuButton` without a menu does not react to the keyboard, so it cannot serve for both.
- **The type is called "Bibliograph"** instead of "In Bibliograph", next to names such as "Zotero", and the field with it "Type" instead of "Content".
- **The dialogs name the type in their title,** and a tooltip says that it cannot be changed later.
- **The menu is only rebuilt when the types change,** because the overview is loaded again after every change, also those of others, and the menu may be open.

## Also fixed

Text that somebody was entering in one of the windows of `access_admin` was lost when users, groups, projects or libraries changed elsewhere. Filling the list again removed the selection for a moment, and the fields with it.
