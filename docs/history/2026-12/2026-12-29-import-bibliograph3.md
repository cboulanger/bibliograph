# Import from Bibliograph 3

Status: built on 2026-12-29.

## Goal

`scripts/migration/import_bibliograph3.py` takes over a database of Bibliograph 3 into a library that exists already. The source is a dump by `mysqldump`. The library "LS Baer" was the first one.

```bash
uv run python scripts/migration/import_bibliograph3.py dump.sql baer data/libraries/ls-baer.db --dry-run
```

Without `--dry-run`, the script first makes a copy of the library beside it (`ls-baer.db.<time>.bak`), and then writes everything in one transaction. The server can run, but users have to reload the page afterwards.

## Decisions

- **A script, not a plugin or a command of the server.** An import happens once for each database. The application itself still knows nothing about version 3.
- **It writes with the class `Copy` of `references`,** not through `LibraryStore`, which would set the present time as the date of creation, and could stop in the middle. The script therefore checks the version of the tables, and has to be adapted when they change.
- **Keys follow from the prefix and the ID in the source.** A second run adds only what is missing. It changes no item that is there, and brings back none that was deleted.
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

- Searches that find nothing are left out, and the script lists them.
- Folders with a query that also contain items remain as folders too.
- Searches match only the beginning of words, and tags include keywords, so the results differ a little from the old ones.
