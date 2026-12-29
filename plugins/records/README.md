# Records in databases

Links an item with its records in databases such as Crossref, OpenAlex or the catalogue of the German National Library, and compares them.

## What you can do

The page "Relations" of the editor begins with the section "Records in databases". Each line is a link to one record, and the badge at the right names the database that has it.

**Find records:** click "Find records …". Bibliograph asks all databases for the DOI or the ISBN of the item. If it has neither, it asks for the title and the first name. Tick the records that describe the item and click "Add links".

The records that fit best come first in each database. One is ticked already if it is certainly the same publication:

- It has the same DOI or ISBN, and the title agrees.
- Or title, first name and year are the same. For articles and chapters, also the journal or book, or volume and first page.

Nothing is ticked if several records of a database fit equally well, or if only the year differs, because this is another edition.

**Find records for many items:** select them in the table, and choose "Find records …" in the menu "Tools" or in the menu below the table. Databases are asked one after the other, until one has a certain match. The item then gets the link, and nothing else in it changes. The progress is shown below the table, where you can also cancel. Links that were added stay.

- Items that have a link already are left out.
- If there are only records that could be right, nothing is added. At the end, Bibliograph offers to select these items, so that you can go through them one by one.

**Compare:** click the arrows beside a link. The window shows in which parts the record differs from the item. Tick what you want to take over. Fields that are empty in your library are ticked already, others are not, because databases make mistakes too.

**Links of names:** if a name is printed in the same way at both sides, its link with the GND, ORCID and the like can be taken over without changing the name.

Items that you add with [Search in other services](../sources/README.md) have the link from the start.

## Databases

Each database is connected by another plugin, which can be switched off separately:

- [Crossref](../crossref/README.md)
- [OpenAlex](../openalex/README.md)
- [Library catalogues](../library_catalogs/README.md), such as those of the German National Library and K10plus

Administrators set the order of the databases in the menu "Admin", "Plugins", "Records in databases": drag an entry, or use its arrows. "Find records" shows the records in this order.

The order and the ticks also apply when many items are looked up at once, or many [references from a PDF](../reference_extraction/README.md). Then the databases are asked one after the other, until one has a certain match. Those without a tick are left out there, but still asked for single items.

## Good to know

- A link is a [relation](../relations/README.md) "has the record", so it is part of the [knowledge graph](../graph/README.md), of the export and of the note in Zotero libraries.
- The DOI has a line of its own. It comes from the field DOI and leads to the publisher, not to a database. The link to Crossref opens the data as Crossref supplies it.
- An ISBN can stand for several printings. Compare edition and year before you tick a record. For chapters, the ISBN is not used, because it belongs to the book.
- If you switch a database off, its links stay, and appear among the other relations.
- The type of the item, tags, notes and the field "Extra" are never changed.
- DOI and ISBN, or title, name and year, are sent to the databases only after a click.
