# Citing in Word

An add-in for Microsoft Word that finds items of your Zotero libraries while you write. You type a few words, press a hotkey, and the citation stands in the text. It is a normal citation of Zotero: Zotero's own add-in formats it, edits it, and writes the bibliography.

Searching with the hotkey is faster than the dialog of Zotero, because Bibliograph keeps an index of all your libraries, and because Zotero does not go through the whole document after each citation.

## Installing the add-in

You need Word for Mac 16.88 or later, or Word for Windows 2408 or later, together with the add-in of Zotero. Word on the web and LibreOffice are not supported.

In the menu beside "Cite" in the toolbar, choose "Citing in Word …". The page that opens has the file for Word and says where to put it. Its address is that of Bibliograph with `word/install.html` at the end. The address of Bibliograph has to begin with `https://`.

The first time, choose "Bibliograph" in Word under "Add-ins", and log in at the side with your account.

## Citing

1. Type an opening bracket and a few words, such as `(luhmann rechtssoz`. A page follows after a comma: `(luhmann rechtssoz, 45`.
2. Press Cmd+Option+B, on Windows Ctrl+Alt+B. The matches appear at the side, and the best one is marked.
3. Press it again to insert the marked match. Cmd+Option or Ctrl+Alt with the arrow keys marks another one, and a click inserts it at once.

The bracket and the words turn into the citation. "Refresh" in the tab of Zotero brings it into the style of the document, and so does every other command of Zotero.

- **If the match is not there,** type more words and press the hotkey again. Parts of words are enough.
- **Without a bracket,** the selected text counts, or else the last word.
- **The order:** names count more than years, and years more than titles. What you have cited last comes first among equals.
- **Several items, prefixes, or a citation without author:** click into the citation and choose "Add/Edit Citation" in the tab of Zotero.
- **Styles with footnotes:** insert the footnote first, and type the words there.

## Good to know

- Only libraries in [Zotero](../zotero/README.md) with a copy in Bibliograph are searched. Those that are used directly are left out, because every search would have to wait for Zotero. The add-in names them.
- Items of Bibliograph's own libraries do not appear, because Zotero does not know them.
- New items in Zotero appear after the next synchronization. Opening Word with the add-in starts one if the last is old.
- Documents that keep their citations as bookmarks are not supported. Choose "Fields" in the document preferences of Zotero.
- The add-in loads a script from Microsoft, as every add-in for Word has to.
- Bibliograph remembers for each user which 500 items they cited last, only for the order of the matches. It is deleted with the account.
