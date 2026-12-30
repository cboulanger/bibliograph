# Import from Bibliograph 3

Status: built on 2026-12-29. Since 2026-12-30, the script writes a [library archive](2026-12-30-library-archive.md) instead of the tables of a library.

## Goal

`scripts/migration/import_bibliograph3.py` turns a database of Bibliograph 3 into an archive, from which Bibliograph creates a library. The source is a dump by `mysqldump`. The library "LS Baer" was the first one.

```bash
uv run python scripts/migration/import_bibliograph3.py dump.sql baer ls-baer.bibliograph.zip
```

With `--dry-run`, the script only reports what the archive would contain. Administrators import the archive with "Library from an archive …" in the menu "Admin", and choose name, ID and project there.

## Decisions

- **A script, not a plugin or a command of the server.** An import happens once for each database. The application itself still knows nothing about version 3.
- **The target is an archive, not a database.** The first version wrote into the tables of `references`, so it had to know their version, make a copy of the library, and be able to run twice. Now the plugin that creates the library checks and writes everything, and the script needs neither a server nor a library.
- **Keys follow from the prefix and the ID in the source,** so that every run gives an item the same key.
- **Nothing gets lost silently.** Values without a field of their own are lines `bibliograph3.<column>: <value>` in `extra`. The names of the users who created or changed a record are left out.

## Mapping

| Source | Library |
| --- | --- |
| `reftype` | The types that the import of BibTeX uses, and the original as `tex.referencetype` in `extra`. `journal`, an issue of a journal, becomes an article, the only type with journal, volume and issue |
| `author` of `collection` and `proceedings` | Editors, unless there are others. Bibliograph 2 stored them in the wrong field |
| `title`, `subtitle` | One title, unless it contains the subtitle already |
| `year`, `month`, `date` | One date, as `2003-05` if the month can be read |
| `_category`, `keywords` | Tags. `size`, the older category, only if there is no newer one |
| `location` (room) | `archiveLocation` |
| `_owner`, `affiliation` | `archive` |
| `key`, `lccn` | `callNumber`, if there is a number in it |
| `annote`, `contents` | Notes |
| `note` | `extra` |
| Marked as deleted, or only in folders in the trash | In the trash |
| Records without any content | Left out |

Names are split at `;`, line breaks and backslashes, and at `/` or "and" only if there is a person on both sides. What does not look like `Family, Given` stays a name with one part. If something such as "(Hg.)" or "u.a." was removed, the original is in `extra`.

## Folders that search

About half of the folders were saved queries, such as `location = "429" and category = "*Migration*"`. Bibliograph 4 has no such folders, but saved searches, so they become searches such as `archiveLocation:"429*" tag:"Migration*"`.

- Searches that find nothing are left out, and the script lists them. As it has no search index, it looks whether the text is anywhere in the field, as version 3 did. A search for the middle of a word is therefore kept, although it finds nothing in Bibliograph 4: in "LS Baer", "Beratung" is one that found "Rechtsberatung".
- Folders with a query that also contain items remain as folders too.
- Searches match only the beginning of words, and tags include keywords, so the results differ a little from the old ones.

## Check

The archive of "LS Baer" was imported into an empty installation and compared with the library that the first version of the script had written. All 6,341 items, 138 notes, 9,027 names, 50 folders and 5,539 entries in folders are the same, with keys and dates.
