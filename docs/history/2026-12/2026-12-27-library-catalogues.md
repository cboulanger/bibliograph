# Settings of the library catalogues

Administrators choose the catalogues of the plugin `library_catalogs` in a list with ticks, and add others in a dialog that asks the server for the technical data. This replaces a text field with a line for each catalogue and `|` between six parts.

## Why

The text field asked for the name of the record format and the search language of the server. Mistakes appeared only when a user searched. Switching a catalogue off meant deleting its line, and after any change the whole text was stored, so that corrections in a new version no longer arrived.

## Decisions

Christian approved the first three on 2026-12-27, after a [spec](https://claude.ai/artifact/Ak5uHsuDr4Yuz69ERn9hUV) with [drawings](https://claude.ai/artifact/5uXdhKc37FzfWQtUohfPdb) of three concepts.

- **A list and a dialog.** A form beside the list would have been the second list in the plugin manager, without room for the results of a trial. Fields with labels alone would still have asked for the technical data.
- **A kind of setting for all plugins,** `list`, instead of a window of this plugin. Plugins still describe their settings on the server and write no forms.
- **More catalogues that come with the plugin** are a later step, switched off at first, because each has to be tried.
- **The server describes itself** with the operation `explain` of SRU. `sru-marc` reads its name, indexes and formats.
- **Changes are stored at once,** like the switch of the plugin above the list. The rest of the window is not built again after that, so that the focus and "Undo" stay.
- **IDs instead of positions.** A source was known by its line number, so an open search window could search in the wrong catalogue after a line was removed.
- **For catalogues of the plugin,** only the tick is stored.
- **The stored text of the first version** is converted when the plugin starts. A line that was not changed becomes the catalogue of the plugin, one that is missing is switched off, and all others become own catalogues.
- **All fields that can be chosen can also be entered,** because servers are incomplete. The choice has a filter, because swisscovery has more than 450 indexes.

## Differences from the spec

- **Several MARC 21 formats:** the spec wanted to try them one after the other. All three of the German National Library return usable titles, so this would not have decided anything. The one with the shortest name is chosen (`MARC21-xml`, not `MARC21plus-1-xml`), and a trial without readable titles marks the field.
- **Version 1.2 of SRU** is used if a server refuses 1.1, as the National Library of France does.
- **The characters `<<` and `>>`** around articles, which Swiss and Austrian libraries write, are left out of titles.
- **The reason of a refusal** has both parts, `details` and `message`, because the German National Library writes "Unsupported index" into the first and the index into the second.

## What was tried

With the real servers on 2026-12-27: the German Music Archive, the ZDB, swisscovery (the look-up and searches for words and ISBNs, and wrong conditions and formats), and the National Library of France (no MARC 21). K10plus, GVK, SUDOC and the Austrian network could not be reached from the place of development.
