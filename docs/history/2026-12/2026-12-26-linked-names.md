# Opening linked names

A click on the name of a linked entry removed the link. It opens the entry in a new tab now, and `×` beside it removes the link.

## Decisions

- **The identifier is the address.** Those of ORCID, GND, ROR and GeoNames are web addresses, so `references` needs no extension point for this. `urn:issn:` and `urn:uuid:` have no page, and their names are plain text.
- **Only `http` and `https` are opened,** because identifiers can come from imported files.
- **Removing stays in `references`,** so that it also works without the plugin `authorities`.
- **Viewers can open entries.** In a read-only library, the editor disables the single parts of the persons instead of the whole field.
- **Renaming an entry does not change the version of the items** that are linked to it, because their content stays the same. So the editor also accepts a loaded item with the version that it already shows. Before, it ignored this item, and the link kept the old name (#374).
