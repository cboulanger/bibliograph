# The page "Duplicates"

Status: step 1, finding duplicates, was built on 2026-12-29. Christian approved the recommendations of the [spec](https://claude.ai/artifact/688C9KcVvZeyGNQf34QzZ8) and its [visual concept](https://claude.ai/artifact/5HSUfJegysxKzPVwPsrgTc).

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

## Differences from Zotero

Zotero searches only within one library, accepts any common author and a year of difference, and drops pairs with different DOIs or ISBNs. Here these are "possible", because hardcover and paperback have different ISBNs.

## Decided while building

- **The same ISBN and title, but another year,** is a probable duplicate, as the spec says. `match()` calls it another edition, because a database has a record for each printing.
- **Almost the same title, but different identifiers** of the same kind is no match. Articles in a series often have such titles.
- **"Already linked" contains only similar items in other libraries.** Two copies in the same library can still be merged, whatever connects them. How items are connected is a matter of "Locations", to which the heading leads.
- **Libraries that plugins keep for themselves,** such as "Cited references", are searched only while one of them is open.
- **The number is loaded for every selected item,** after 0.3 s, because users go through the table with the arrow keys. In a trial with 62,000 invented items, the search took 0.1 ms for one item, and reading them into the index 2.6 s once.
