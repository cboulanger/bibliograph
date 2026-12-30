# Library archives

Exports a whole library as one file, and creates a library from such a file. Use it to move a library to another server, to make a copy of it, or to take it to Zotero.

## Exporting

Choose "Export library …" in the menu "Library". This needs the role "Manager". When the archive is ready, your browser saves it as `<library>.bibliograph.zip`.

**The archive contains everything that is in the library, also the trash and all notes.** Everybody who has the file can read it, so be careful whom you give it to.

## Creating a library from an archive

Administrators choose "Library from an archive …" in the menu "Admin", then a file, and then the name, the ID and the project of the new library. An archive always becomes a new library. It is never added to one that exists already.

## What is in the archive

| | To Bibliograph | To Zotero |
| --- | --- | --- |
| Items, folders, tags, notes | Yes | Yes |
| Files of attachments | Yes | Yes |
| Relations between items | Yes | No |
| Links of names with authority files | Yes | No |
| Dates of creation and change, trash | Yes | No |
| Saved searches | Yes | No |
| Settings, members, snapshots | No | No |

If a plugin has stored something in the library that the archive does not contain, or if a file is missing, you get a message after the export.

## Importing into Zotero

1. Unpack the archive.
2. In Zotero, choose "File", then "Import …" and "A file".
3. Choose `library.rdf`. It has to stay beside the directory `files`.

A library with several thousand items takes some minutes. Zotero adds a line such as `Translators: _:n2` to the field "Extra" of items that have translators. It does the same with its own exports, and you can delete these lines.

## Good to know

- Libraries in [Zotero](../zotero/README.md) can be exported if an administrator has set up a copy of them in Bibliograph. Files are then fetched from Zotero, which can take long.
- Relations to items of other libraries lead nowhere on another server.
- If something goes wrong during the import, the new library is deleted again.
- Exported archives are deleted from the server after a day.
- An archive is no replacement for regular backups, see [Backup](../backup/README.md).

## Settings

| Setting | Default |
| --- | --- |
| Largest archive (GB), before and after unpacking. The directory for temporary files needs as much space | 10 |

The format of the file is described in the package [library-archive](https://github.com/cboulanger/bibliograph/blob/main/libraries/library-archive/README.md).
