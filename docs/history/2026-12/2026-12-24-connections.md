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
