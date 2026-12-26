# Several links for each name

A name could have one link with an authority file, which was shown below the fields. It can have several now, and a linked name replaces the fields of the form. Christian reviewed the concepts before this was built, and chose the form with labels for the authority files and one dialog with links and search.

## Decisions

- **Identifiers are ordered lists.** `Creator.pids`, `ItemContent.pids` and `ItemQuery.pids` replace the single values. The first one that has a name gives the name that is shown and sorted by. There is no separate setting for the preferred authority file, because the order says it.
- **An empty list removes the links** of a field in `ItemChange`. A name has at most 20 links.
- **One table, `references_links`,** has the links of persons and fields. The migration takes over the old links and builds the index for the search again, which contains the names of all links.
- **The printed name stays** in the item, for citations and exports. The form hides its fields while a name is linked, so the dialog has them. If it is empty, it gets the name of the entry.
- **Nothing is stored before "Save",** neither new entries nor other names for entries. The printed name and the links are saved as one change, so that no version in between exists. If the user closes the dialog, nothing changes.
- **Suggestions are never links by themselves.** Authority files name other identifiers for the same person. The dialog offers them, and the user adds them. Only those of authority files that can be asked here are offered.
- **The route `describe_entry`** returns what is known about a linked entry, and asks the authority file if necessary. If this fails, the link stays, and the dialog says why there is no information.
- **ORCID entries have institutions.** The record of a person does not contain them, but the search by the ORCID does. Entries that were stored without them are fetched again.
- **MARC records supply the GND number and the ORCID** of a person, no longer only the first one.
- **`points.names` changes:** contributions have `edit` and `files` instead of `choose`. `references` shows the labels of the authority files and does not know them itself.
- **Without the plugin `authorities`,** a linked name has the button "Remove the links", so that its fields can still be reached. The labels are then the hosts of the addresses.
- **The title above the form shows the names of the entries,** as the table does.
- **Viewers** can open the dialog, but not change anything.

With 50,000 items that have three links each, a page of the table takes 0.2 seconds or less for each order.
