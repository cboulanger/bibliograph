# Duplicates

Finds items that describe the same publication as the selected one, in all libraries that you can open.

## What you can do

Select an item, and click "Duplicates" below the editor. The number beside the name shows whether there are any. The list is grouped by library, with the open library first.

- **Look at an item** with a click on it. This also works for other libraries.
- **Say that items are not the same:** tick them, and click "Not the same". They are not suggested any more, neither to you nor to others who use the library. To take it back, open "Marked as not the same" below the list.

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

## Good to know

- **"Already linked"** has similar items in other libraries that the relation "is the same as" connects with this one, for example because you have copied them. They do not count as duplicates.
- **You see only libraries that you can open.** If others have marked something as not the same, you see that too.
- **"Not the same" is a relation,** which you also find on the page "Relations", see [Relations](../relations/README.md). It belongs to the selected item. If you cannot change the open library, it belongs to the other item.
- **Not found** are notes, attachments and items in the trash. Zotero libraries without a copy in Bibliograph are not searched either, because all their items would have to be fetched first. The page names them.
- **After a start of the server,** the first search takes longer, because the libraries have to be read.
