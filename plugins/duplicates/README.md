# Duplicates

Finds items that describe the same publication as the selected one, in all libraries that you can open, and merges them.

## What you can do

Select an item, and click "Duplicates" below the editor. The number beside the name shows whether there are any. The list is grouped by library, with the open library first.

- **Look at an item** with a click on it. This also works for other libraries.
- **Merge items:** tick them, and click "Compare and merge …", see below.
- **Say that items are not the same:** tick them, and click "Not the same". They are not suggested any more, neither to you nor to others who use the library. To take it back, open "Marked as not the same" below the list.

**To go through a whole library,** click "Duplicates" above the trash in the sidebar. The table then shows all items that have probable or possible duplicates in this library, and the page lists those of the selected item. What you merge or mark disappears from the table. A search there finds only among these items.

## What counts as a duplicate

The text at the right tells why an item is in the list. Probable duplicates are ticked at first, possible ones are not.

| What agrees | Shown as |
| --- | --- |
| DOI, ISBN or another identifier, and the title | Probable |
| Title, first author and year. Articles and chapters also need the same journal or book, or the same volume and first page | Probable |
| Title and first author, but the year is missing, or DOI or ISBN differ | Possible |
| An identifier, but not the title | Possible |
| First author and almost the title, as after a typing error. The numbers in the titles have to be the same, and the years may differ by one | Possible |
| Title and first author, but another year | Folded, under "Other editions" |

A subtitle may be missing in one of the two. Case, accents and punctuation do not matter.

## Merging

The window has a column for each item, and a line for each field in which they differ. Click on the values that you want to keep. At first, those of the selected item are chosen, and where it has none, those of another item. Below, "What happens" tells what each click changes.

**In the same library,** one item remains. "Keep this item" in the head of a column decides which one. It gets the chosen values, and the folders, tags, notes, attachments, links of names and relations of the others. These go to the trash. Relations of other items lead to the item that remains. In Bibliograph's own libraries, a file that is attached twice is kept once.

**In other libraries,** each keeps its own item, because others may use it. All of them get the relation "is the same as" to each other, so that the page [Locations](../locations/README.md) shows them together. With "Take over the values", the item there gets the chosen values too. Its tags, folders, notes and attachments, and the fields "Extra", "Call Number", "Archive", "Loc. in Archive", "Library Catalog", "Accessed" and "License", stay as they are.

- **Libraries that you cannot change** stay as they are. The other items note the relation.
- **Different types** can be merged. The window names the values for which the chosen type has no field.
- **Undo** is possible until you select another item. Items that somebody has changed since then stay as they are, and are named. Later, you still find the merged items in the trash.
- **If somebody changes an item** while the window is open, nothing is merged, and the window shows the items again.
- **If a library does not answer,** the others are completed, and the message names it. Merge again later.
- **At most 20 items** can be merged at once.

## Good to know

- **"Already linked"** has similar items in other libraries that the relation "is the same as" connects with this one, for example because you have copied them. They do not count as duplicates.
- **You see only libraries that you can open.** If others have marked something as not the same, you see that too.
- **"Not the same" is a relation,** which you also find on the page "Relations", see [Relations](../relations/README.md). It belongs to the selected item. If you cannot change the open library, it belongs to the other item.
- **Not found** are notes, attachments and items in the trash. Zotero libraries without a copy in Bibliograph are not searched either, because all their items would have to be fetched first. The page names them.
- **"Duplicates" in the sidebar** counts only what is in the open library, so an item with a duplicate in another library is not there. The entry is missing for Zotero libraries without a copy.
- **After a start of the server,** the first search takes longer, because the libraries have to be read. In a library with many thousand items, the entry in the sidebar appears after some seconds.
