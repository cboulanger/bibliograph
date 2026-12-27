# Connections

Phase 5 of the [modernization spec](https://github.com/cboulanger/bibliograph/issues/336). How to use it: [Plugin development](../../development/plugin-development.md).

## Groundwork

- **`context.web()`** sends all requests to other services. Four plugins need the same limits, repetitions and error messages, and plugins cannot import each other.
- **`PluginSettings`** describes the settings of a plugin for the whole installation on the server, and `access_admin` shows a form for them. So plugins that have only a server side can be configured, and none of them needs a form of its own.
- **The window "Administration" has a page "Plugins":** switching on and off, errors, settings, and the keys for the whole installation. Every user finds their own keys under "Settings".
- **The client never receives a stored key.** It only shows whether there is one.
- **`context.directory`** is a place for files of a plugin. The spec names `authorities.db` as the third file of the core. It is a file of the plugin `authorities` now, because the core gets nothing that only one plugin needs.
- **Plugins may call routes of the core** with `context.request("core.…")`. The rights are checked on the server as before.

## Crossref, OpenAlex and library catalogues

- **One page for all services.** The spec has one import plugin for each service. They would all have the same search field, table and button, so `sources` has these, and `crossref`, `openalex` and `library_catalogs` only have a server side that implements `ItemSources`.
- **The server adapts the items to the library.** A service describes an item with general fields. `sources` replaces them by those of the type in the library's schema, because the schema of a remote library can differ. What does not fit is kept in `extra`, as Zotero does, and types that a library does not have are reported.
- **Identifiers come only from the service.** Crossref has the ORCID iDs that publishers supply. Those of OpenAlex belong to the persons whom OpenAlex has recognized, which can be wrong; but the printed name stays, so a citation is never wrong because of it. Journals get their ISSN as identifier if its check digit is right.
- **Catalogues speak SRU and MARC 21.** One parser reads all of them, and administrators can add catalogues in the settings, one line for each. K10plus and the German National Library are built in. The text of the user becomes one condition for each word, without the characters that have a meaning in the query language.
- **Persons who only examined a thesis or owned a copy are left out**, as well as printers.
- **Limits:** OpenAlex and Crossref show at most the first 10,000 results. OpenAlex supplies names as one text, so the family name is a guess for names with several parts.
- **Tried with the real services** on 2026-12-24: Crossref, OpenAlex and the German National Library gave sensible items. K10plus reset every connection from there, so it is untried. The tests use answers written after the documentation of the services.

## Authorities

- **One plugin with all authority files** (ORCID, GND, ROR, GeoNames, ISSN) instead of one for each. They share the file, the background work and the window, and each needs only some lines.
- **`authorities.db` is shared by all libraries, and each library has copies of the names it needs.** SQLite can sort and search only within one file, and libraries have files of their own. The table `references_entities` contains the copies, marked by `own = 0`. The order is: name that the library has given, name of the authority file, printed name.
- **`references` works without the plugin.** It asks the interface `Authorities` if there is one. `names()` returns at once what is known. The rest is fetched by a thread, and the event `NamesChanged` tells the store to renew the names. When the plugin starts, it asks for all names that are missing.
- **Records are fetched again after 90 days** if an item contains them, unknown identifiers after 30 days, and after errors the time doubles from one hour to a week.
- **Equivalent identifiers:** a search for an ORCID iD also finds items with the number of the same person in the GND, if one of the two records names the other one. Only direct connections count, because one mistake in a file would otherwise join many persons.
- **Nothing is linked by name.** The window searches for the printed name, but never selects a result. It also creates entries of the library (`urn:uuid:…`) for names that no file has, and lets a library show another name for an entry.
- **Point `names` of `references`:** plugins contribute how users find an entry. Without a contribution, there is no button.
- **GND through lobid** (replaced on 2026-12-27, see [GND from the German National Library](2026-12-27-gnd.md)), because its answers are JSON and need no key. **Journals through Crossref**, because the ISSN portal has no free interface. **GeoNames** needs the name of a user, which an administrator enters as a key; before, it is not offered.
- **Tried with the real services** on 2026-12-24: ORCID, ROR and Crossref's list of journals. Exact names come first since then, because `Nature` was the ninth result for `Nature`. Crossref needs 5 to 13 seconds for one journal, which only the background work notices. lobid.org reset every connection, so the GND is untried, and GeoNames needs the name of a user.
- **Printed names go to these services only** when a user searches. Identifiers of items are sent to fetch their names. Switch the plugin off if an installation may not do this.

## LDAP

- **Who may log in is decided by the filter for users.** The first login creates the user in Bibliograph. As the spec says, groups are taken over, but give access to nothing yet.
- **First a search, then a login with the entry that was found.** This also works if users are in several branches, and one filter fits OpenLDAP and Active Directory. If the filter finds several entries, nobody is logged in.
- **Certificates are always checked.** Servers with a certificate of their own need it in the store of the system, or in the file that the variable `SSL_CERT_FILE` names. For `ldap://`, StartTLS is on unless an administrator switches it off.
- **The plugin is off by default**, because most installations have no LDAP server. The library is `ldap3`, which needs no C libraries.
- **Tried with OpenLDAP** with and without encryption, with a wrong certificate, and with an anonymous search. The tests use the simulated server of `ldap3`.

## Citations

- **`citeproc-py` formats on the server.** `citeproc-js` is the reference implementation and more complete, but its licence (CPAL or AGPL) does not fit the MIT licence of Bibliograph without a decision about it. There are no Python packages of `citeproc-lua` and `hayagriva`. All of them read the same styles, so the engine can be exchanged in `engine.py`.
- **`adaptations.py` corrects the engine** by replacing some of its methods: names with `initialize="false"`, titles that take the place of missing names and then appeared twice, punctuation in American quotation marks, German ordinal numbers, the space after numbers in the bibliography. It also remembers the macros of a style; before, 100 items in the Chicago style took 47 seconds, now about 3.
- **The engine does not escape HTML.** A title with a script would have run in the browser. So `<`, `>` and `&` are replaced by private characters before it formats, and by entities afterwards. Only the tags that Zotero allows in titles survive.
- **At most 100 items at once**, because some styles compare all items to distinguish them. A bibliography in a file is a matter of the export, which has no limit.
- **Citations use printed names,** as decided on 23 December, not those of the authority files.
- **14 styles are included,** with their licence (CC BY-SA 3.0) in `server/styles/README.md`. Installations add others as files in `data/plugins/citations/styles`; they are read when the plugin starts. DIN 1505-2 is replaced by its successor ISO 690, and the NLM style is left out because the engine formats its dates wrongly.
- **The words of a style follow the language of the interface,** unless the style is made for one language. An item without a language counts as one in this language, because only English titles get capital letters.
- **Copying gives formatted and plain text.** Browsers offer the clipboard only with HTTPS. Without it, the older command `copy` is used.
- **Known limits:** no citations with several items, page numbers or prefixes, and no plugin for word processors. These can use the route `format_items` later.

## Backup

- **A snapshot is a copy of the file of a library,** made with SQLite's backup function while the library is in use. It contains the tables of all plugins, and can be opened with any tool for SQLite.
- **Restoring replaces the content in place** and at once, in one transaction of SQLite. Whoever reads at this moment sees the old content to the end. Before, the snapshot is copied, checked, updated by all migrations, and adjusted by every `RestoreStep`. If something fails, nothing has changed.
- **Versions go on.** `references` gives everything a version after the last one and lists what is gone as deleted. Otherwise a browser that has seen version 12 of an item could overwrite the restored version 12 without a conflict.
- **A snapshot of the present content is made before,** so restoring can be undone.
- **Who manages a library can restore it,** because this changes the work of everybody. Editors do not see the snapshots.
- **Regular snapshots** are made every 24 hours, and 14 are kept; administrators can change both. A library that has not changed gets no new one. "Save and check" in the settings makes them at once.
- **The snapshots of a library belong to a random mark in its file,** not to its ID. A new library with the ID of a deleted one must not show the content of the old one. The snapshots of deleted libraries stay in `data/plugins/backup/libraries` until an administrator deletes them.
- **Only for libraries of the kind `local`.** The content of others belongs to a system with its own backups, and an older copy would be replaced by the next synchronization.
- **The file with users and rights** (`app.db`) is copied too, to `data/plugins/backup/app`. It can only be restored by hand: stop the server, put the file in the place of `data/app.db`, and delete `app.db-wal` and `app.db-shm`.
- **Snapshots are on the same disk.** Against the loss of the disk, copy the directory `data/plugins/backup` to another place. Its files with the ending `.db` are complete at any time, unlike the databases in use.
- **The toolbar can scroll now.** With the new buttons, it was wider than small windows, and "Log out" was cut off.

## Notes

- **Notes are HTML, as in Zotero, and the editor shows plain text.** A line is a paragraph. A note with any other format, for example with bold words, is shown without it and cannot be changed, because saving would lose the format. An editor for formatted text can come as a plugin.
- **Notes are items with their own versions,** so two users can write in different notes of an item. If both change the same one, they are asked, as for fields.
- **What the user is writing stays in place** with the focus when somebody else adds or deletes a note.
- **Attachments are only listed,** with a link if they have an address that starts with `http`. There is no storage for files yet. (Libraries in Zotero have one since [the plugin for Zotero](2026-12-25-zotero.md).)
- **Exports contain the notes** as plain text: `N1` in RIS, `annote` in BibTeX, and a column `note` in CSV. BibTeX and CSV files give them back as one note for each item. `N1` in RIS files goes to the field `extra` as before, because it has all kinds of remarks there.
- **The search index contains the text of a note** and not its tags.

## Found on the way

- **The tree of folders waits while a mouse button is pressed.** Changes of other users replaced its nodes, so a folder that was being dragged at that moment was not moved. The changes appear when the button is released. Widgets that can be dragged or dropped on should not be replaced during a drag.
