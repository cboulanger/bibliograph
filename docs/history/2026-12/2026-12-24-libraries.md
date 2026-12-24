# Libraries

Phase 3 of the [modernization spec](https://github.com/cboulanger/bibliograph/issues/336). How to use it: [Content of libraries](../../development/plugin-development.md#content-of-libraries).

## What was built on the server

- **`library_api`:** the models of items, folders and names, and two interfaces. `LibraryStore` gives plugins access to the content of libraries, `LibraryProvider` connects libraries of another system.
- **Plugin `references`** (required): the store, Zotero's item types and fields, and the routes for table and editor.
- **Plugin `folders`** (required): the routes for folders.
- **Simulated remote system** in `tests/plugins`: versions, conflicts, delays, small batches, and a schema of its own. All tests of the store that apply to both kinds run for local and remote libraries.

## What was built in the client

- **Plugin `references`:** the table of items, the editor next to it, and buttons to create, delete and reload.
- **Plugin `folders`:** the tree in the sidebar. Items and folders can be dragged onto folders.
- **Core:** `dialogs.choose()`, an initial text for `dialogs.prompt()`, and the condition `when` of commands.

## Decisions about the server

- **Reading always uses the library's own file.** For a library of another system, the file holds a copy. A provider therefore only delivers changes since a version and accepts writes; search, sorting and paging exist once and work without a connection. The spec's single "provider interface" became these two.
- **A write goes to the other system first,** and is stored here only if it was accepted. After a conflict, the store fetches the current state and returns it.
- **Two version numbers.** Clients see the version of our file, which also counts changes that the other system does not know, such as identifiers. The version of the other system stays in the store.
- **Every object in a call has its own result.** One conflict does not stop an import of many items. Zotero works the same way.
- **Printed name and identifier are separate values:** `fields` and `creators` contain what is printed, and the PID is stored next to it. The spec described a value that is either text or a PID. Separate values keep the printed name in every case, and can be passed to Zotero as they are.
- **An identifier goes with its printed name.** If a field is emptied, or if the printed name is changed in the other system, the identifier is removed. It is kept if the printed name is changed in Bibliograph, because the editor shows it.
- **Zotero's schema is part of the plugin,** reduced to types, fields, roles and their English and German names. `plugins/references/update_schema.py` renews it. Which fields can have a PID is our own list in that file. Zotero publishes the schema for use by other programs, but the repository states no licence.
- **Libraries have a kind,** `local` or that of a provider. It is stored in the list of libraries and cannot be changed.
- **Deleting is final** until the plugin `trash` exists. Deleting a folder keeps its items.
- **Moving items between folders never conflicts** with other changes. The server repeats it with the new version.

With 50,000 items, all with linked names, a page of 100 rows takes 0.1 to 0.4 seconds to sort and read, and saving one item about 1 ms.

## Decisions about the client

- **Changes are saved when the user leaves a field,** as in Zotero. There is no button to save and no list of unsaved changes, so other users see a change at once and conflicts stay small.
- **Changes of different fields are combined.** The user is asked only if somebody else has changed the same field, and then chooses one of the two versions. All persons of an item count as one field, and so do all tags.
- **A field in which somebody is typing is never overwritten** by a change that arrives. The two are compared when the user leaves the field.
- **If saving fails, the text stays.** The field is marked, and the reason is shown above the form.
- **The form is built from the schema of the library,** so it also shows the fields of other systems. If the user chooses another type, fields with the same meaning are kept, and the user is asked before content is lost.
- **The table loads only the rows it shows.** The selection consists of keys, because the position of a row changes when others edit.
- **Other plugins control the table through the state `query`.** The tree of folders only sets `query.folder`; a search can work the same way.
- **Dragging an item onto a folder moves it** out of the open folder. With Ctrl, or from "All items", it is only added.
- **Opening a library fetches the changes of the other system in the background.** The copy can be used meanwhile. If this fails, the status bar says why, and "Reload" tries again.
- **Identifiers are shown below the printed name** and can be removed. Choosing them comes with the plugin `authorities`.

## Not included

- Notes and attachments below an item are part of the server interface, but the client does not show them yet.
- If the browser tab is closed while the user is typing, the change of that field is lost.

- `authorities.db`, equivalent PIDs, and the registration of kinds of PIDs come with the plugin `authorities`. Until then, names come from the library's own entities or are the printed ones.
- Files of attachments.
- A provider for a real system. [What one for Zotero would need](2026-12-24-zotero-check.md) was checked with public libraries.
- Long operations as jobs. A request can change up to 1,000 items.
