# Everyday functions

Phase 4 of the [modernization spec](https://github.com/cboulanger/bibliograph/issues/336). How to use it: [Content of libraries](../../development/plugin-development.md#content-of-libraries).

## What was built

- **Store:** a search index, and a trash as a property of items.
- **Plugin `search`:** the query language, search in all libraries, and saved searches.
- **Plugin `trash`:** moves items into the trash and back, and empties it.
- **Plugin `clipboard`:** copies items to another library, with notes, attachments, identifiers and their names.
- **Plugin `import_export`:** reads and writes BibTeX, RIS and CSV.
- **Plugin `access_admin`:** a window for users, groups, projects and libraries, and a page to change one's own password.
- **Plugin `preferences`:** settings of each user, with extension points for settings of other plugins. The first one is the language.

## Decisions about search

- **The index belongs to the store, the language to the plugin `search`.** The store has to update the index together with the items, and its index is of use to other plugins. A `QueryLanguage` translates what users enter into conditions, so another plugin can offer a different language.
- **One row in the index for each field, person and tag.** Therefore, `publisher:reclam` works for all fields of all schemas, also those of other systems, without a list of columns.
- **The index contains printed names and those that belong to identifiers.** Both can be found. If a name changes, the store updates the index of its items at once. The spec has a job for this; it can follow with `authorities.db`, where one name can occur in all libraries.
- **Words match the beginning of words,** without regard to case and accents. `"…"` finds exact words. Operators are written in capitals, so that titles with "and" or "or" can be entered as they are.
- **Mistakes are reported,** for example an unknown field, instead of finding nothing.
- **Search in all libraries reads only the rows it shows.** Each library sorts its own results, and they are merged page by page.
- **Saved searches belong to a library** and are shared by its users, as in Zotero.

**Test with real data,** as the risk table of the spec asks for: 11,615 different entries from the bibliographies in TeX Live, mostly those of Nelson Beebe, repeated up to 50,000 items. A request, including the sorted rows, took:

| Search | 1 library with 50,000 items | 100 libraries with 500 items each |
| --- | --- | --- |
| One word, 1,423 hits | 0.2 s | 0.4 s |
| Two words, 4,130 hits | 0.5 s | 0.4 s |
| `the`, 19,542 hits | 0.3 s | 0.4 s |
| `author:knuth year:1980-1990` | 0.2 s | 0.5 s |

Storing an item takes 0.5 to 0.9 ms, including the index. The index needs SQLite 3.43 or newer.

## Decisions about trash and clipboard

- **`trashed` is a property of an item,** as in Zotero. Notes and attachments follow their item, and folders are kept for the case that it is restored.
- **Moving to the trash never conflicts** with other changes, because it can be undone. Emptying it does not delete an item that somebody restores at the same moment.
- **Copying is a job that can be repeated.** The key of a copy follows from the job and the original, so a job that runs again after a restart creates nothing twice.
- **What the other library has no field for is reported,** not dropped silently.

## Decisions about import and export

- **Printed names are never changed.** The test of phase 4 imports a BibTeX file, edits it, exports it and compares all names. The 11,615 real entries mentioned above also keep all names, and so do names with commas, "and", braces and LaTeX characters.
- **BibTeX is read by our own parser.** What we need is small, and libraries differ in how they treat names and mistakes. A missing brace damages only one entry.
- **What our fields cannot hold is kept** in the field `extra` as `tex.<field>: <value>`, as Better BibTeX does for Zotero, and is exported again.
- **Exported files are UTF-8,** not ASCII with LaTeX commands. All current BibTeX programs can read it.
- **An import is a job, but reading the file is not.** So mistakes in the file are reported at once. The content stays in memory, because the job queue would store it in its database. After a restart, the user has to import the file again.
- **Duplicates are not detected.** This comes with the plugin `duplicates` after 4.0.
- **CSV cells that a spreadsheet would run as a formula** start with an apostrophe, which the import removes.
- **RIS cannot distinguish** "Smith, Inc." from a family and a given name. BibTeX is the format without losses.

## Decisions about the user interface

- **"Delete" moves items into the trash without a question.** The action `discard` of `references` is optional, so the core works without the plugin `trash`: then a question comes first, and deletion is final. In the trash, "Delete" is final too.
- **The search field narrows down what the table shows,** a folder or the trash. It checks the text before the table changes, so a mistake does not empty the table.
- **Results from all libraries have a page of their own,** because the table always shows one library. A double click opens the item in its library.
- **The buttons "Copy" and "Paste" have no keyboard shortcuts,** as Ctrl+C has to work for text in the editor. Within a library, "Paste" adds the items to the open folder; in another library, it copies them.
- **An import asks for its folder.** A new folder with the name of the file is recommended, because it can be checked and undone easily.
- **Waiting for a job is part of the core** (`context.waitForJob`): two plugins need it, and handling lost events is easily done wrong. Showing progress is left to plugins.

## Decisions about administration and preferences

- **`access_admin` and `preferences` are required plugins,** as in the spec. The core offers the methods, such as `Access.set_member`, and the plugins the routes and the window. The IDs of plugins have underscores, because they are Python packages.
- **Managers of a project administrate it in the same window,** but see only their projects. They add members by the login name and receive no list of all users.
- **Managers can add only libraries that they manage.** Otherwise they could lift the limit "read-only" of a library that belongs to others.
- **Administrators cannot take away their own rights.** So one always remains.
- **Users are locked out, not deleted,** because other data can refer to them.
- **Deleting a library needs its ID,** because it cannot be undone. A project can be deleted without losing content.
- **Changes of members and roles apply at once,** each with its own request. Two administrators cannot overwrite the lists of each other.
- **All clients read their session again after a change,** so new libraries appear without a reload. The event has no content, because everybody receives it.
- **A new password ends all sessions of the user.**
- **The server does not know what a setting means.** It stores JSON values by user and key. The client keeps the defaults, so a new default applies to everybody who has not chosen something else.

## Not included

- There is no window for switching plugins on and off and for stored secrets yet. The routes exist. This fits phase 5, which brings the first plugins with secrets.

- The editor still does not show notes and attachments. They are kept, copied and moved into the trash with their item. (Done in [phase 5](2026-12-24-connections.md#notes).)

- Notes and attachments are not exported. (Notes are since [phase 5](2026-12-24-connections.md#notes).)
