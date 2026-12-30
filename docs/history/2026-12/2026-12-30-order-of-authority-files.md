# Order of authority files, and a plugin for the GND

At Christian's request, administrators decide in which order the window for linking names offers the authority files, and the GND has a plugin of its own. Before, ORCID was always the first one for persons, and the code for the GND was a part of `authorities`.

## Decisions

- **One order for all kinds of names.** The window shows only the files that have names of the right kind, so a single list is enough: with "GND, ORCID, ROR, GeoNames", persons and places begin with the GND. A list for each kind would be more exact, but five lists are much to maintain.
- **It is a sortable list in the settings** of `authorities`, as the order of the databases in `records`. The list has no ticks, because a plugin can be switched off as a whole.
- **GeoNames is in the list even if its user name is missing,** so that the order can be decided before.
- **Until somebody changes the order, it is the same as before.** `AuthoritySource` has a `suggested_place` for this, as `ItemSource` has. Files that are added later come last once an order is stored.
- **`gnd` provides one source,** that of the service which is chosen. Before, both services were sources with the same ID, and only one of them was ready.
- **`AuthoritySourceChanged` is a new event** of the plugin API. When another service for the GND is chosen, entries for which the old one did not answer are fetched at once. `authorities` did this itself before, and now does it for any file.
- **Entries that were fetched stay** in the file of `authorities`, which stores those of all plugins.
- **ORCID, ROR, GeoNames and the journals stay** in `authorities`. They could become plugins in the same way.

## After the update

The choice of the service for the GND moved from the settings of `authorities` to those of `gnd`, and is not taken over. Where lobid was chosen, it has to be chosen again.
