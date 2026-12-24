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
- **Not tried with the real services:** the environment in which this was written cannot reach them. The tests use answers written after the documentation of the services.

## Authorities

- **One plugin with all authority files** (ORCID, GND, ROR, GeoNames, ISSN) instead of one for each. They share the file, the background work and the window, and each needs only some lines.
- **`authorities.db` is shared by all libraries, and each library has copies of the names it needs.** SQLite can sort and search only within one file, and libraries have files of their own. The table `references_entities` contains the copies, marked by `own = 0`. The order is: name that the library has given, name of the authority file, printed name.
- **`references` works without the plugin.** It asks the interface `Authorities` if there is one. `names()` returns at once what is known. The rest is fetched by a thread, and the event `NamesChanged` tells the store to renew the names. When the plugin starts, it asks for all names that are missing.
- **Records are fetched again after 90 days** if an item contains them, unknown identifiers after 30 days, and after errors the time doubles from one hour to a week.
- **Equivalent identifiers:** a search for an ORCID iD also finds items with the number of the same person in the GND, if one of the two records names the other one. Only direct connections count, because one mistake in a file would otherwise join many persons.
- **Nothing is linked by name.** The window searches for the printed name, but never selects a result. It also creates entries of the library (`urn:uuid:…`) for names that no file has, and lets a library show another name for an entry.
- **Point `names` of `references`:** plugins contribute how users find an entry. Without a contribution, there is no button.
- **GND through lobid**, because its answers are JSON and need no key. **Journals through Crossref**, because the ISSN portal has no free interface. **GeoNames** needs the name of a user, which an administrator enters as a key; before, it is not offered.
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
