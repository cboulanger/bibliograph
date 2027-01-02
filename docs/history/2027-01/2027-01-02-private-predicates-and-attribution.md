# Private predicates, and who created and changed items

The knowledge graph shall record who created each item and who changed it, and when. These are data about people's work, so they stay inside Bibliograph. That needs a list of predicates that never leave it, which is useful for other relations too.

Three pull requests: the private predicates, then the records, then the people from Zotero groups. The list comes first, so that no record can get out in between.

## Decisions by the user

- An item has at most one `bg:createdBy`, and one `bg:modifiedBy` for each user who has changed it, with the time of that user's latest change.
- The object is the user: the address of the profile at Zotero, or else `<base address>/#user:<ID>`.
- Managers and administrators can query private triples in SPARQL.
- All members see in the editor who changed an item, visitors never.
- Administrators can switch the recording off, and delete what was recorded.
- The ORCID iDs of users are a separate plugin.

## Private predicates

The list has three sources: the core (`bg:createdBy`, `bg:modifiedBy`, which only the server writes), vocabularies of plugins (`is_private`, `private_predicates()`), and the setting of `relations`.

- **One place decides:** `PrivatePredicates` in the core. Exports, archives, copies, public libraries and the store ask it. A test goes through all ways out.
- **Details can be private too.** The relation goes out without them, and without its ID if no detail is left.
- **The setting takes full addresses and the prefixes of our own vocabularies.** Prefixes of vocabularies that administrators add could disappear, and then the relations would leave Bibliograph without notice.
- **Zotero:** the store sends public statements only, and adds the private parts again when an item comes back. If a predicate becomes private later, its lines disappear from the note with the next change of the item, and the local copy keeps them.
- **Zotero without a local copy:** there is no place for private relations, so new ones are refused. Those from before stay, because they would be lost otherwise.
- **The graph** has two more graphs for each library: private statements, and the entries that only they mention. A query gets them only if it may, so no query has to be rewritten. If the list changes, the graphs are built again.
- **The right to private triples counts for each library.** If a query covers several, only those that the user manages contribute them. Administrators need access to a library, as for everything else, but not the right to manage it.
- **They have to be asked for,** with a tick or `private=true`, so that a general query such as "all triples of this item" does not contain them by accident. The results can be saved, because whoever may see them can copy them anyway.

Limits: the setting applies only while `relations` is switched on. A relation that is taken from the list again reaches Zotero only with the next change of the relations of its item.
