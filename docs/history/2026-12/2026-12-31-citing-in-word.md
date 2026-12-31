# Citing in Word

Status: built, 2026-12-31. Christian chose the way in the [spec](https://claude.ai/artifact/F53335xTZyFGNkKsPWW9vi), and tried a version with fixed data in Word for Mac 16.118 first.

## Goal

Looking up references with Zotero's add-in for Word is slow. A small add-in finds them faster in Bibliograph, and inserts them in such a way that Zotero's add-in does everything else.

## Decisions

- **An add-in for Word**, not an app for the Mac: one code for Mac and Windows, and Word's official interface. The matches appear at the side, not at the cursor, because add-ins cannot open anything there.
- **Words in the text and a hotkey**, not a field for searching: add-ins cannot give the focus back to the document ([office-js issue 316](https://github.com/OfficeDev/office-js/issues/316)), so each citation would need a click.
- **The list is shown first**, and a second press inserts.
- **Fields as Zotero writes them.** Zotero finds the item by its address, and uses the CSL data until it has the item. `plainCitation` and `formattedCitation` are left out: then Zotero replaces the text without asking whether to keep changes.
- **Only libraries in Zotero with a copy.** Zotero cannot find other items, and without a copy each search would wait for Zotero.
- **An index of its own**, one file for all libraries. The search of the plugin `search` needs about 0.1 s for 43 libraries, this index a few milliseconds. It finds parts of words, which matters for German compounds. Nobody waits for it to be updated: one thread follows the changes.
- **The CSL data are in the index**, so that a request opens no library.
- **`to_csl` moved from `citations` into the plugin API**, because it works on the types there. The spec had a package in `libraries/`, which could not use them.
- **Plain JavaScript without a build.** The page is small, runs only in Word, and is loaded without the client.
- **Addresses below `/word/`**, not below the API, because Word stores them.
- **The file for Word is made in the browser**, which knows the address of the server. The server itself may only know the one behind the proxy. Each server has its own ID, so that several can be installed side by side.

## Learned in Word for Mac

- `Range.insertField` writes the code of a field, but its text then stands behind the field. Office XML works.
- When the pane opens, it takes the focus, and Word reports no cursor any more. So the add-in keeps the range of the words.
- One `context.sync()` takes 15 to 150 ms, so reading uses only one.
- After a change of the version in the manifest, Word reported that the add-in was no longer available. So the manifest stays as it is, and the files have `Cache-Control: no-cache` instead.
- With the pane open, reading took 14 to 51 ms, and writing 145 ms.

## Not included

- Creating footnotes. The user inserts them first, and the add-in says so.
- Several items in a citation, prefixes and "suppress author": the dialog of Zotero does this with these citations too.
- Items of Bibliograph's own libraries, even if they have a copy in Zotero.
- Word on the web and LibreOffice.

Not tried yet: Word for Windows, and footnotes in the real Word.
