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

Limits: the setting of `relations` applies only while `relations` is switched on. A relation that is taken from the list again reaches Zotero only with the next change of the relations of its item.

## Who has created and changed items

- **Rows, not statements:** a table of `references` in the file of each library has the creator and the latest change of each user. Statements would appear in the editor, in exports and in Zotero, and each change would be a change of the relations. The graph makes triples of the rows.
- **The store records,** because all changes pass through it. What nobody has started, such as a synchronization, is not recorded, and neither is a save that changes nothing. Files count for the attachment, not for its item.
- **Copies and imports** are created by whoever copies or imports, at that time. The archive does not contain who has created the items.
- **The user's ID is stored, and the address is found when somebody queries.** So a user who renames the account at Zotero, or connects one later, keeps the whole history. If addresses change, only the items of these users are described again.
- **Address without a profile:** `<base address>/#user:<ID>`, or `urn:x-bibliograph:user:<ID>` as long as there is no base address.
- **The name at Zotero** comes from the account with which the user signs in, or else from the owner of the stored key. Keys from before this change are known after the user has opened "New library", "Zotero" once. Zotero does not document how the address of a profile comes from the name; `profile_address` does the same as `slugify` in the code of its server.
- **Users are `foaf:OnlineAccount`,** not persons, because the same person can be the author of an item. Plugins can connect both with `PeopleFacts`, which was made for the ORCID iD.
- **In the editor** at the end of "About". Viewers have no such page, so they see it below the fields.
- **The setting has three values,** because "switch off" and "delete" are different wishes. Nothing in a version of a library shows that the records are gone, so the event `ContributionsDeleted` tells the graph.

## People from Zotero groups

The web API names the creator and the last editor of an item, in groups only, and the editor only if it is somebody else. It does not tell when the last editor has changed the item, and `dateModified` is not always this time.

- **The replica keeps them** beside the objects (`authorships`, `authors`), not in the data of the items, which would be uploaded. Replicas from before fetch all items once more; nothing else changes in them.
- **The time of a change** is `dateModified` if it has changed since the last synchronization, and otherwise the time of the synchronization. The first time, it is not known, so there is none.
- **What Bibliograph knows comes first.** The store notes a creator from Zotero only if it has none, and the replica names nobody for items that were uploaded from here: Zotero would say that the owner of the key has created them.
- **People have the ID `zotero:<number>`,** as names can change. Their name and address are stored with the records, since nothing else knows them, and are replaced when Zotero sends new ones. They are deleted with the records.
- **A user with an account at Zotero is one person** with the one who works there. The account for signing in counts more than the owner of the key. If several users have a key of the same account and none signs in with it, nobody can tell who it was, so it stays a person of its own.
- **Without a local copy,** the editor asks Zotero, unless administrators have chosen to delete the records. The graph leaves these people out, because it would have to ask for every item.

Limits: of several editors between two synchronizations, only the last one is known. When Bibliograph uploads the content of a file, Zotero changes the attachment itself, and names the owner of the key. Only `FakeZotero` was used for tests; the format of the answers comes from the documentation and from public groups.
