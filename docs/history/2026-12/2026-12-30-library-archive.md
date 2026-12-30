# Library archives

Status: built on 2026-12-30.

## Goal

One file contains a whole library: items, folders, notes, attachments with their files, relations, trash and saved searches. From this file, Bibliograph creates the library again, on the same or another server, under the same or another ID. Zotero can import the same file after it was unpacked, as far as its own format allows.

Before, nothing did this. BibTeX, RIS and CSV lose folders and files, a snapshot goes back only into its own library and has no files, and the backup of the installation contains everything or nothing.

The import from Bibliograph 3 writes such an archive instead of a database.

**Not a goal:** adding an archive to a library that has items already, keeping two libraries in step, and members or rights. Regular backups stay with `backup`.

## What Zotero offers

Zotero has two ways, checked in its source of October 2026 and its translators "Zotero RDF" and "RDF":

| Way | Content | As a format for us |
| --- | --- | --- |
| Copy of the data directory: `zotero.sqlite` and `storage/` | Everything, all libraries together | No. It is the internal format of the app, it changes with versions, and it would replace the user's whole data |
| "Export Library…" as Zotero RDF, with notes and files | Fields, creators, tags, collections, notes, files | Yes, for exchange. Not as the only format, see below |

An import of Zotero RDF does not restore everything, even between two Zotero libraries: the importer drops `dateAdded` and `dateModified` and gives items new keys. The format has no place for the trash, and of the relations it has only "related", which the importer ignores. Identifiers of names and statements of Bibliograph are unknown to it. So a file that is faithful **and** readable by Zotero needs two descriptions of the same library.

## Approaches

| | Content of the archive | For | Against |
| --- | --- | --- | --- |
| A | Copy of the SQLite file, and the files | Least work. Tables of all plugins are included | Tied to the versions of our tables. The script for version 3 still has to write our tables. Zotero cannot read it |
| **B** | JSON for Bibliograph, Zotero RDF for Zotero, and the files | Independent of our tables, readable by other programs, the script needs no database | Each plugin with tables of its own has to add its part. Items are in the file twice |
| C | Only Zotero RDF, with additions in a namespace of our own | One description | Reading RDF back without losses is much work: several fields share a property there. If the file is edited elsewhere, our additions no longer fit |

**Decision: B.** The JSON is what Bibliograph reads. The RDF is written from the same data and never read, so the two cannot contradict each other for us.

## The file

`<library>.bibliograph.zip`, a normal ZIP file:

```text
manifest.json              format and version, name and ID of the library, time, numbers of objects
folders.jsonl              one folder in each line
items.jsonl                one item, note or attachment in each line
names.jsonl                names that only this library knows
parts/search.json          what a plugin keeps in the library, one file for each
files/ABCD2345/Smith.pdf   as in Zotero's directory `storage`
library.rdf                for Zotero, refers to files/
README.txt                 what this is, and how to import it into Zotero
```

- **Items have the form of Zotero's web API** (`itemType`, `creatorType`, `collections`, `dateAdded` …), which is documented and which `zotero-replica` uses already. What only Bibliograph knows, identifiers of names and statements, is in a property `bibliograph` of its own.
- **Keys, dates and the trash are kept.** Versions are not, a new library begins with its own.
- **Files are found by the key,** with name, media type and MD5 in the line of the attachment. The checksum is compared when the archive is read.
- **`library.rdf` leaves out the trash,** because it could not mark it, and items would come back as normal ones.
- **`manifest.json` has the version of the format.** A newer version is refused, with a message that says so.

## Parts

### Package `libraries/library-archive`

Reads and writes the file. It knows nothing about Bibliograph, takes and returns plain data, and never has all items or files in memory. The script and the plugin use it, so neither imports the other.

- `ArchiveWriter`: `add_folder`, `add_name`, `add_item` with the file of an attachment, `add_part`, `finish`
- `ArchiveReader`: checks the manifest, then returns folders, items, files and parts one by one
- `zotero_rdf`: writes `library.rdf`. The translator of Zotero is the reference for the form, but its code is not copied

### Plugin `library_archive`

- **Export:** "Export library …" in the menu "Library", for managers, because the archive contains the trash and all private notes, like a snapshot. A job writes the file, then the browser downloads it. It is deleted after a day.
- **Import:** "Library from an archive …" in the administration, for administrators, because it creates a library. A window asks for name, ID and project, with those from the archive as proposals. A job reads the file and shows the progress.
- **The file is uploaded in parts** of 50 MB, because servers in front of the application limit the size of a request: our template for nginx allows 200 MB.
- **Always a new library.** If anything fails, the new library is deleted, also after a stop of the server. So there is no half-finished state, and no question which version of an item is right.
- **Libraries in Zotero** can be exported if there is a copy in Bibliograph. The import makes a library of our own of it. Files that are only in Zotero are fetched for that, which can take long.

### Extension points in the plugin API

| New | Why |
| --- | --- |
| `LibraryStore.fill(library, folders, items, entities)` | Writes into an empty library with given keys and dates, in one transaction. `save()` always sets the present time. An `OriginalItem` brings its file with it, because `add_file()` makes a new attachment with the file name as title |
| `ArchivePart` with `write(library)` and `read(library, data)` | Lets a plugin add what it keeps in the file of the library. `search` is the first. `backup` has one that says that nothing gets lost |
| Event `LibrariesChanged` | A plugin has created a library, so the sidebars of the users have to show it |

`reference_extraction` has tables in the library too: citations that were found in PDFs, and decisions about them. They can become a part later. The export names the plugins whose data is missing, so that nothing gets lost silently.

## What comes back

| | Bibliograph → Bibliograph | Bibliograph → Zotero |
| --- | --- | --- |
| Fields, names, tags, folders | Yes | Yes, for types and fields that Zotero has |
| Notes, attachments with files | Yes | Yes |
| Relations within the library | Yes | No |
| Relations to other libraries | Kept as they are. On another server they lead nowhere | No |
| Identifiers of names | Yes | No |
| Keys, original dates, trash | Yes | No |
| Saved searches | Yes | No |
| Names of entities of the library itself | Yes | No |
| Settings, members, snapshots | No | No |

For Zotero: unpack the file, then "File", "Import …", and choose `library.rdf`. It has to stay beside `files/`.

## Safety

The file comes from outside, so the import trusts nothing in it: names go through `safe_name()`, entries with paths that are not expected are refused, every object is validated like a request, and the size of what is unpacked is limited by the setting `max_size` and counted while reading, not taken from the headers. Fields that this version does not know go to `extra`, and the user is told how many items this concerns. Notes are cleaned when they are shown, as everywhere.

An archive contains private notes and files. It has no passwords or keys: the settings of the library, such as the login for a WebDAV server, are left out.

## The import from Bibliograph 3

```bash
uv run python scripts/migration/import_bibliograph3.py dump.sql baer ls-baer.bibliograph.zip
```

- The mapping stays as it is. Only the end changes: `ArchiveWriter` instead of our tables.
- **No database is needed, not even a temporary one.** With it, the dependency on the version of the tables, the copy of the library and the transaction disappear, and also the option to run it twice into the same library.
- **Saved searches** that find nothing are left out as before. The script now decides this from the records of version 3 with the meaning that the query had there, because it has no search index.
- The present library `ls-baer` stays as it is. The archive can be imported beside it under another ID, and the two compared.

## Tests

- **Round trip:** a library with every type of item, nested folders, trash, notes, files, identifiers, statements and searches is exported and imported under another ID. Apart from versions, both have to be the same. This is the test that decides whether the plugin does what it promises.
- With `FakeZotero` for a library in Zotero with a copy.
- Damaged files: wrong checksum, `../` in names, unknown version, more data than announced, missing files.
- **`library.rdf` with a real Zotero.** Its form is checked in our tests, but whether Zotero reads it, only Zotero can show. It was tried once, with version 11.0 beta 13 in a profile and data directory of its own:
  - One item of each type, and the 5,568 items of "LS Baer" that are not in the trash, arrived with their fields, names, tags, notes, files and folders. Zotero only writes ISBNs with hyphens and line breaks in fields as spaces.
  - The paths of files have to be encoded like addresses. Without that, names with `#` or `%` were not found.
  - The code that would read "related" is switched off in Zotero, and names in roles such as translator leave a line in "Extra". Zotero's own export has the same losses.
- The script: the archive of the small dump, and the 6,341 items of "LS Baer" compared with the present library.

## Left out

- **Reading Zotero RDF.** A library in Zotero can come through a synchronized copy and its archive already, which also keeps dates and the trash. Reading Zotero's RDF is only needed for people without an account at zotero.org, or for exports that they get from others.
- **Commands** for administrators without a browser, and a part for `reference_extraction`.
