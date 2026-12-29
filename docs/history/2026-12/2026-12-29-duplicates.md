# The page "Duplicates"

Status: built on 2026-12-29. Christian approved the recommendations of the [spec](https://claude.ai/artifact/688C9KcVvZeyGNQf34QzZ8) and its [visual concept](https://claude.ai/artifact/5HSUfJegysxKzPVwPsrgTc).

## Goal

A page of the editor lists the items that look like the selected one, in all libraries that the user can open, and merges them. Within a library, one item remains, as in Zotero. Across libraries, each library keeps its item, and all of them get `owl:sameAs` to each other.

| Step | Content |
| --- | --- |
| 1. Find | The page with number, reasons and "Not the same" |
| 2. Merge | A window that compares the items, merging within and across libraries, undo |
| 3. A whole library | "Duplicates" above the trash in the sidebar |

## Decisions

- **A plugin of its own, `duplicates`,** which needs `references`, `relations` and `trash`.
- **A list in the page, the comparison in a window.** List and comparison side by side, or all items as columns in the page, need more space than the editor has.
- **The package `reference-matching` decides** what is the same. Its method `Index.matches()` returns all matches with a reason. `match()`, for records from databases, allows only one certain match, but a library can contain the same publication often.
- **The index of publications moved** from `reference_extraction` to `references`, behind the interface `PublicationIndexes` of the plugin API. The two plugins share one index for each library, so that it is read only once.
- **Typing errors:** titles that agree to 90 % are possible duplicates, but only if the numbers in them are the same. "Handbuch … Band 1" and "Band 2" agree to 96 %. Roman numbers count too.
- **"Not the same" is the relation `owl:differentFrom`** at the selected item, so it holds for all users and appears in the knowledge graph. If the user cannot change the open library, the other item gets it.
- **Libraries without a copy are not searched.** `LibraryContent.can_read_all()` tells which these are, at present those in Zotero in the mode "direct". The page names them.

- **Merging across libraries deletes nothing** in the other libraries, because their users would lose the item.
- **The chosen values are written into the other libraries too,** with a tick for each. Without it, an item there gets only the relation.
- **Notes and attachments do not go to other libraries.** They can be private. Copying by dragging does this already.
- **Different types can be merged,** with a warning about values that get lost.

## Differences from Zotero

Zotero searches only within one library, accepts any common author and a year of difference, and drops pairs with different DOIs or ISBNs. Here these are "possible", because hardcover and paperback have different ISBNs.

## Decided while building

- **The same ISBN and title, but another year,** is a probable duplicate, as the spec says. `match()` calls it another edition, because a database has a record for each printing.
- **Almost the same title, but different identifiers** of the same kind is no match. Articles in a series often have such titles.
- **"Already linked" contains only similar items in other libraries.** Two copies in the same library can still be merged, whatever connects them. How items are connected is a matter of "Locations", to which the heading leads.
- **Libraries that plugins keep for themselves,** such as "Cited references", are searched only while one of them is open.
- **The number is loaded for every selected item,** after 0.3 s, because users go through the table with the arrow keys. In a trial with 62,000 invented items, the search took 0.1 ms for one item, and reading them into the index 2.6 s once.

### Merging

- **The server gets choices, not values:** the versions of the items that the user has seen, and for each line the number of the item whose value is wanted. So nothing can be written that no item has.
- **Values count as different if they are not exactly the same.** "Compare with Crossref" ignores case and dashes, but here the user chooses between two ways of writing.
- **A library without the tick that has several of the items** is cleaned up all the same. The item that remains there keeps its values, and only its gaps are filled from the others of this library.
- **The order of writing:** the item that remains, its notes and attachments, relations of other items, and the trash last. If one step fails, this library keeps all its items, and merging again completes it. A relation that cannot be redirected leads to an item in the trash, and the one that remains has the relation "replaces" to it.
- **Undo:** the server returns what each changed item was like, only the parts that were changed, and the client sends it back. Nothing is stored on the server. The items come back first, then relations and notes, then the values.
- **`dcterms:replaces` is the trace of a merger.** The plugin `zotero` keeps it in Zotero's own property `dc:replaces`, by which Zotero finds the item that remains. A test with the real server on 2026-12-29 showed that it accepts the property from us, for new and existing items, with one or several entries, and that it can be removed. Whether the Zotero application follows it was not tested.
- **Items that were merged in Zotero** therefore have the relation "replaces" in Bibliograph too. Before, it was not shown. `RemoteItem.removed_statements` tells which relations the user has removed, because a copy that was read earlier does not know this one and must not delete it.
- **Zotero's own `owl:sameAs`** cannot be removed. If it leads to a merged item, it stays, and the new relation is added.
- **Libraries in Zotero without a copy** cannot search for relations. There, only those relations of other items are redirected that the merged item has too, such as "related".
- **`copy_names` and `new_pids`** moved from `clipboard` and `records` to the plugin API.

### A whole library

- **A new parameter `among` of `ItemQuery`** names a set of items that a plugin determines, through the interface `ItemSet`. `references` knows nothing about duplicates, and sorting, searching, export and pages of the table work as in a folder. A route of the plugin's own would have needed all of this again.
- **What counts:** probable and possible duplicates in the same library that nobody has marked as something else. Other editions and items in other libraries do not count, so the number tells what can be cleaned up here.
- **Only what has changed is compared again.** The plugin remembers which items look the same, for each library, in memory. The first time after a start of the server, all items are compared, in parts of 500, so that others can use the index in between.
- **The time depends on the first authors,** because only items with the same one or with the same identifier are compared. In a trial with 62,000 invented items, comparing all took 6 s. Many thousand items with the same first author, such as "Anonymous", take longer.
- **The entry always appears,** also with the number 0, as in Zotero. It is missing for libraries without a copy, and until the items are counted.
- **The groups are not marked in the table.** The columns can be sorted freely, and with the usual order by author, duplicates are mostly next to each other. The page shows the group of the selected item.
