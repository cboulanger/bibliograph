# The library interface and real Zotero libraries

The [modernization spec](https://github.com/cboulanger/bibliograph/issues/336) asks for a check at the end of phase 3: is `LibraryProvider`, see [Libraries](2026-12-24-libraries.md), wide enough for Zotero? A throwaway provider read five public libraries through it on 2026-12-24. Nothing was written to Zotero, and the provider is not part of the repository.

**Result:** the interface is wide enough for reading a library, with search, table and folders. Before a provider that also writes, it needs the additions below. None of them changes how the store works.

## What was read

| Library | Items | Folders | First fetch |
| --- | --- | --- | --- |
| `users/475425` (Zotero's public test library) | 240 | 15 | 3 s |
| `groups/300568` | 227 | 0 | 4 s |
| `groups/113737` (DARIAH, Doing Digital Humanities) | 1,580 | 12 | 44 s |
| `groups/2914042` (Interlisp) | 1,900 | 50 | 40 s |
| `groups/538215` (Biblia Arabica) | 2,664 | 3 | 60 s |

## What fits

- **All 6,611 items were stored,** with notes, attachments, annotations and trash. Types, fields, printed names, order of persons, folders and parents were the same as in Zotero.
- **Our schema is complete:** it has all types, fields and roles of Zotero's current schema (version 42), except for annotations, which are left out on purpose.
- **Fetching only the changes works.** A copy of an older state of each library, brought up to date with `changes(since)`, was the same as a new copy, deleted items included. If nothing has changed, this takes three requests and 0.2 to 0.5 s.
- **The year** that we find in the date was the same as Zotero's for all 3,806 items for which Zotero has one.
- **Two version numbers and `can_edit()`** are what Zotero needs. A library without key is read-only.

## What is missing

In the order of importance:

1. **Data that only the other system understands.** `ItemContent` has no place for relations (391 items), the kind of a tag, "My Publications", or the time of an attached file. The provider does not get them back when an item is written. Zotero leaves alone what a request does not mention, so most of this survives; but tags are replaced as a whole. **Any change of an item would turn its automatic tags into manual ones,** which concerns 132 of 3,336 items with tags. Proposal: a JSON value in `RemoteItem` that the store keeps and passes back unread.
2. **Folders in the trash.** Zotero has them (8 of 50 in one library, with 10 items), `RemoteFolder` does not. If the provider delivers them, they look like normal folders. If it leaves them out, the items lose them: they do not come back when the folder is restored, and the next change of the item would remove it from the folder in Zotero too. Proposal: `trashed` in `RemoteFolder`.
3. **Large libraries.** `changes()` returns everything at once. Zotero needs about 2.4 s for 100 items, so 18,403 items (`groups/4530692`, estimated from 12 pages) take 7 to 8 minutes. During this time nobody can write in the library, there is no progress, and an interruption loses everything. Storing them takes 5 s, so the store is not the problem. Proposal: `changes()` delivers parts, and the first fetch is a job.
4. **The address of a library.** `Library` has an ID, a name and a kind, but no place for "group 113737". The provider would need a table of its own. Proposal: an address that the provider checks when the library is created.
5. **`context.web()`** returns only the content of an answer. Zotero sends the version of the library, the number of results and the request to slow down (`Backoff`) as headers, expects JSON when something is written, and reports a conflict with status 412. Proposal: a method that returns status, headers and content, and accepts JSON.
6. **One bad item stops everything.** If the parent of an item is missing, the database refuses the whole fetch. This did not happen with real data. Proposal: the store leaves out such items and reports them.
7. **Files and annotations.** What Zotero says about a file or an annotation fits into `fields`, but the editor would show it as normal text. Fields need a mark for "not for the form".

## Not tested

- **Writing,** which needs a key and a library for tests. After Zotero has accepted an item, the store keeps what it has sent. If Zotero stores something else, for example a cleaned-up note, the copy would not notice, because the version is the same. `RemoteResult` may have to contain the stored item.
- **Private libraries.** A Zotero key can exclude notes. The copy is the same for all users, so if a user with such a key fetches the changes, the others may never get these notes.

## Decision

**Later:** the plugin exists since 2026-12-25, and solves these points in another way, see [Zotero](2026-12-25-zotero.md).

The interface stays as it is for now. The additions belong to the plugin for Zotero, which the spec lists under "Later", because only that plugin can show whether they are right. Points 1 to 4 come first there, since they change interfaces or tables.
