# Plugins

One directory per feature, see [Plugin development](../docs/development/plugin-development.md). Each has a README that explains what it does. `sample` shows how the parts fit together. It is switched off by default and can be deleted.

## Libraries and items

| Plugin | Content |
| --- | --- |
| [clipboard](clipboard/README.md) | Copies items to other folders, and items and folders to other libraries. |
| [duplicates](duplicates/README.md) | Finds and merges items that describe the same publication, in all libraries of the user. |
| [folders](folders/README.md) | Required. The folders of a library, as a tree beside the table. |
| [locations](locations/README.md) | Shows the folders that contain an item, also those of its copies in other libraries. |
| [markdown_editor](markdown_editor/README.md) | Edits notes as Markdown, with buttons and a preview. |
| [note_viewer](note_viewer/README.md) | Shows notes with their formatting, as in Zotero. |
| [ocr](ocr/README.md) | Recognizes the text of scanned PDFs. |
| [pdf_viewer](pdf_viewer/README.md) | Shows attached PDF files, page by page. |
| [references](references/README.md) | Required. Items of libraries with their fields, persons and names: storage, table and editor. |
| [relations](relations/README.md) | Connects items with each other, with entries of authority files and with other addresses. |
| [search](search/README.md) | Search in one library and in all, and saved searches. |
| [text_editor](text_editor/README.md) | Shows and edits attached text files, such as `.txt`. |
| [trash](trash/README.md) | Deleted items stay in the trash until it is emptied. |

## Import, export and citations

| Plugin | Content |
| --- | --- |
| [citations](citations/README.md) | Bibliographies and references in the text in many styles. |
| [import_export](import_export/README.md) | Reads and writes files in the formats BibTeX, RIS and CSV. |
| [graph](graph/README.md) | Writes items and their relations as RDF, gives each item a permanent address, and lets you edit relations as text. |
| [library_archive](library_archive/README.md) | One file with a whole library: to move it to another server, to copy it, or to import it into Zotero. |
| [reference_extraction](reference_extraction/README.md) | Finds the references in the PDF of an item with services of other plugins, and keeps them. |
| [text_import](text_import/README.md) | Finds references in bibliographies, footnotes and PDFs with a language model. |
| [word_citations](word_citations/README.md) | An add-in for Microsoft Word: a hotkey finds items of Zotero libraries and inserts them as citations of Zotero. |
| [zotero](zotero/README.md) | Libraries in Zotero, either used directly or with a local copy that is synchronized in both directions. |

## Services on the web

| Plugin | Content |
| --- | --- |
| [authorities](authorities/README.md) | Links names with entries in ROR, GeoNames and the list of journals. Other plugins add authority files. |
| [citation_data](citation_data/README.md) | Finds out which items cite each other, and adds these relations. Other plugins connect the services. |
| [crossref](crossref/README.md) | Search in Crossref, which has the metadata of most publications with a DOI. |
| [inference](inference/README.md) | Connects language models of several providers, which other plugins use. |
| [library_catalogs](library_catalogs/README.md) | Search in the catalogues of libraries, such as K10plus and the German National Library. |
| [gnd](gnd/README.md) | Links names with entries in the GND, the authority file of the German-speaking libraries: persons, organizations and places. |
| [grobid](grobid/README.md) | Finds the references in PDFs with a GROBID server, for the plugin `reference_extraction`. |
| [openalex](openalex/README.md) | Search in OpenAlex, an open index of scholarly works of all kinds. Also has citation data. |
| [opencitations](opencitations/README.md) | Citation data from OpenCitations, an open index of more than two billion citations. |
| [orcid](orcid/README.md) | Links names with entries in ORCID, the register of persons in research, and lets users connect their account with their ORCID iD. |
| [records](records/README.md) | Links items with their records in databases such as Crossref, and compares them. Other plugins connect the databases. |
| [sources](sources/README.md) | Finds items in services such as Crossref and adds them to a library. Other plugins connect the services. |
| [wikidata](wikidata/README.md) | Links names with items in Wikidata: persons, organizations, publishers, places and journals. Also has citation data. |

## Settings and appearance

| Plugin | Content |
| --- | --- |
| [color_scheme](color_scheme/README.md) | Lets users choose the light or the dark version of the theme. Without it, the setting of the operating system applies. |
| [demo](demo/README.md) | A guided tour with an example library. Other plugins contribute its chapters. Switched off by default. |
| [manual](manual/README.md) | Shows the manual of the installed version in a window, with a table of contents and a search. |
| [preferences](preferences/README.md) | Required. Settings of each user, also for other plugins. |
| [url_state](url_state/README.md) | Shows in the address of the page what is open, so that a link opens the same again. |

## Users and maintenance

| Plugin | Content |
| --- | --- |
| [access_admin](access_admin/README.md) | Required. Users, groups, projects and libraries. |
| [backup](backup/README.md) | Snapshots of libraries, made regularly or by hand, and a way back to them. |
| [guest_login](guest_login/README.md) | Temporary accounts for visitors of a public demo. Switched off by default. |
| [ldap](ldap/README.md) | Login with the passwords of an LDAP server, such as OpenLDAP or Active Directory. Switched off by default. |

## For developers

| Plugin | Content |
| --- | --- |
| [sample](sample/README.md) | Notes for each library. Shows plugin authors how the parts fit together, and lets the tests try them. Switched off by default. |
