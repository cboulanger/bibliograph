# Libraries

Phase 3 of the [modernization spec](https://github.com/cboulanger/bibliograph/issues/336). How to use it: [Content of libraries](../../development/plugin-development.md#content-of-libraries).

## What was built on the server

- **`library_api`:** the models of items, folders and names, and two interfaces. `LibraryStore` gives plugins access to the content of libraries, `LibraryProvider` connects libraries of another system.
- **Plugin `references`** (required): the store, Zotero's item types and fields, and the routes for table and editor.
- **Plugin `folders`** (required): the routes for folders.
- **Simulated remote system** in `tests/plugins`: versions, conflicts, delays, small batches, and a schema of its own. All tests of the store that apply to both kinds run for local and remote libraries.

## Decisions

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

## Not included

- `authorities.db`, equivalent PIDs, and the registration of kinds of PIDs come with the plugin `authorities`. Until then, names come from the library's own entities or are the printed ones.
- Files of attachments.
- Long operations as jobs. A request can change up to 1,000 items.
