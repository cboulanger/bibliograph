# The page "Locations"

Status: built on 2026-12-28. Christian approved the recommendations of the [spec](https://claude.ai/artifact/XtCuJuzr28zt6VuQQDCJbP) and its [visual concept](https://claude.ai/artifact/Bc2Ms8dtzevAseuAMvTQBt).

## Goal

A page of the editor shows in which folders the current item is, in its own library and in all others that the user can open. It also shows the `owl:sameAs` relations that connect the copies. A click leads to the folder, also in another library. The way to a folder is shown as breadcrumbs.

## Decisions

- **A plugin of its own, `locations`.** It needs folders and relations, and neither of these plugins should depend on the other. The core did not change.
- **One list, grouped by library**, with the open library first. Two columns and a table were the alternatives. They need more width than the editor has.
- **The whole line is one link** to the last folder. The folders above it do not list the item themselves, so a click on them would lead to a list without it.
- **Copies of copies are found**, but only through libraries that the user can open. Otherwise the page would tell that something exists in a library that is hidden from the user.
- **"is the same as" is folded on "Relations"** and links to "Locations". Relations are still changed there, because "Locations" only shows.
- **No number in the label**, unlike "Citing (7)": it would need a request for each item that the user selects.
- **Loaded only while the page is visible.** Changes in all libraries load it again, and a change of the open folder only moves the highlight.

## How copies are found

`GET /libraries/{library}/items/{key}/locations` searches in breadth, beginning with the item. Each step reads the items of a library together, and follows the relation in both directions. It ends after 100 items, and the page then says that there are more. In a trial with 31 libraries of 2,000 items each, a step took about 12 ms, and a chain through all libraries 0.2 s.

Libraries that do not answer are named below the list. The others are shown anyway.

## Decided while building

- **Long breadcrumbs wrap** to a second line. The concept shortened them in the middle, which hides names.
- **Copies in the trash** appear only at the item that has the relation, because the search for incoming relations leaves out the trash.
- **Copies of a deleted item still belong together:** if two items name the same original, and it was deleted, they find each other, and the original appears as deleted.
- **Libraries with the same name** are told apart by their projects, in brackets.

## Not included

- Adding the item to folders, or taking it out, on this page.
- Finding the same item by its title or identifiers.
