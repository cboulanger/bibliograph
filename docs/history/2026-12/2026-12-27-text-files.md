# Text files

Christian asked for a plugin that shows and edits attached text files, such as `.txt`. Until now, files could be added but not changed.

## What was built

- **Plugin `text_editor`:** one viewer that is an editor too, if the user may change the file.
- **Changing files:** `replace_file` in the interface `Files`, for Zotero with and without a copy, and `Files.replace` in `zotero-replica`.
- **`readFile` and `saveFile` in `Child`** of `references`, for all viewers of files.

## Decisions

- **One widget for reading and writing.** Plain text looks the same in both cases, so there is no choice between a viewer and an editor as for notes.
- **Saved like notes:** when the user leaves the text or closes the window, and also with Ctrl+S.
- **Versions of files are MD5 checksums.** The version of the attachment would not do, because it also changes with its title. Zotero compares the same checksum when a file is uploaded, so without a copy there is no gap between the check and the change. The server sends it as `ETag`.
- **Only UTF-8 can be edited.** Other encodings can only be guessed, and a wrong guess would destroy letters. Marks at the beginning and the ends of lines stay as they are. If a file mixes ends of lines, saving makes them all like most of them.
- **Changed here and in Zotero before a synchronization: both files are kept.** Nobody is there to be asked during a synchronization, and a problem in a list would block the file. Our version becomes a new attachment.
- **A file that was changed here and deleted in Zotero** is a conflict that an editor decides, like other changes.
- **Web pages are left out.** Zotero can pack them into archives together with their images.

## Not included

- Creating an empty text file, and renaming files.
- Colors for syntax, line numbers, and a table for CSV.
- Files in Bibliograph's own libraries, which still store none.

## Check with the real Zotero

`plugins/zotero/tests/real_zotero_files.py` ran on 2026-12-27 against the group made for tests, without failures: small text files are added, changed and read again, directly and through a copy. Name, title, type and parent stay, a late change is refused, and a file changed on both sides before a synchronization is kept twice. The script deletes what it created. It needs access to `files.zotero.net`, from which Zotero sends files; without it, use `--no-download`, which compares only checksums. Large files were not tried.
