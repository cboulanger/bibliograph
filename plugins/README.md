# Plugins

One directory per feature, see [Plugin development](../docs/development/plugin-development.md). `sample` shows how the parts fit together. It is switched off by default and can be deleted.

| Plugin | Content |
| --- | --- |
| `references` | Required. Storage of items for all kinds of libraries, Zotero's types and fields, table and editor |
| `folders` | Required. Folders of a library, with the tree in the sidebar |
| `preferences` | Required. Settings of the users, also for other plugins |
| `color_scheme` | Setting for the light and the dark version of the theme |
| `access_admin` | Required. Administration of users, groups, projects and libraries |
| `search` | Query language, search in all libraries, saved searches |
| `trash` | Trash of a library |
| `clipboard` | Copies items to folders and other libraries |
| `import_export` | Import and export of BibTeX, RIS and CSV |
| `sources` | Search in other services, and import of what was found |
| `crossref`, `openalex` | Connect Crossref and OpenAlex with `sources` |
| `library_catalogs` | Connects library catalogues that offer SRU and MARC 21 with `sources` |
| `authorities` | Links names with ORCID, GND, ROR, GeoNames and ISSN, and supplies their names |
| `citations` | Bibliographies and references in many citation styles, to copy into a text |
| `backup` | Snapshots of libraries, made regularly or by hand, and the way back to them |
| `zotero` | Libraries in Zotero, used directly or with a synchronized copy |
| `ldap` | Login with the passwords of an LDAP server. Switched off by default |
| `sample` | Example |
