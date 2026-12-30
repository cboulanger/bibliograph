# library-archive

Reads and writes one file that contains a whole bibliographic library: items, folders, notes, attached files, and what other programs add. It knows nothing about the application that uses it, takes and returns plain data, and never has all items or files in memory.

```python
from pathlib import Path
from library_archive import ArchiveReader, ArchiveWriter, File, Folder, Item

now = "2026-12-30T10:00:00+00:00"
with ArchiveWriter(Path("books.bibliograph.zip"), "books", "Books") as writer:
    writer.add_folder(Folder("FOLDER22", "Law"))
    writer.add_item(Item("BOOK2222", "book", now, now, fields={"title": "A book"}, folders=["FOLDER22"]))
    file = Item("FILE2222", "attachment", now, now, parent="BOOK2222", file=File("book.pdf", "application/pdf"))
    writer.add_item(file, Path("book.pdf"))
    writer.finish()

with ArchiveReader(Path("books.bibliograph.zip")) as reader:
    for item in reader.items():
        if item.file:
            with reader.open_file(item) as path:
                ...
```

## The file

A ZIP file with these entries:

| Entry | Content |
| --- | --- |
| `manifest.json` | Format and its version, ID and name of the library, time, numbers of objects |
| `folders.jsonl` | One folder in each line |
| `names.jsonl` | One name in each line: what the library itself knows about persons, organizations, journals and places |
| `items.jsonl` | One item, note or attachment in each line. Notes and attachments come after the item that they belong to |
| `files/<key>/<filename>` | The files of attachments, as in the directory `storage` of Zotero |
| `parts/<name>.json` | What one program has added with `add_part()` |
| `library.rdf` | The library for Zotero. It is only written, never read |
| `README.txt` | What this file is |

**Items have the form of [Zotero's web API](https://www.zotero.org/support/dev/web_api/v3/types_and_fields)**, with `key`, `itemType`, `creators`, `collections`, `tags`, `deleted`, `dateAdded` and so on. The fields are properties beside them. What Zotero does not know is in the property `bibliograph` of the item: `pids` has the persistent identifiers of fields that contain a name, `creators` those of the creators in the same order, and `statements` the statements of a knowledge graph.

`VERSION` in `model.py` is the version of this format. A reader refuses an archive with a newer one.

## Files from others

`ArchiveReader` expects that everything can be wrong. It raises an `ArchiveError` with a message for users if

- an entry has a path that is not in the table above,
- a value has a wrong type, a line is missing, or a file does not have its checksum,
- more is unpacked than `max_size` allows. It counts while it reads, and does not believe what the ZIP file says about its size.

It does not know which types, fields and keys the application accepts, so the application has to check them.

## Import into Zotero

`library.rdf` has the form that Zotero's own export "Zotero RDF" writes. Unpack the archive, choose "File", "Import …" in Zotero, and then `library.rdf`. Zotero gives items new keys and dates. The trash is left out, because the format cannot mark it, and so are persistent identifiers and all relations other than "related".

It was tried with Zotero 11.0 beta 13. These losses are in Zotero's importer, and also occur with Zotero's own exports:

- "Related" items are in the file, but Zotero does not read them.
- Zotero writes a line such as `Translators: _:n2` into "Extra" of items with translators and similar roles. The names themselves are right.
- Names are grouped by their roles, so the order of authors and editors among each other is lost.
- A library with 5,600 items takes about seven minutes.

Fields that exist only for one type, such as `bookTitle`, have to be written with their general name, such as `publicationTitle`. Give `ArchiveWriter` a table of them as `general_fields`.
