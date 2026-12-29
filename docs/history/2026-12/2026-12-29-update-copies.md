# Updating copies of an item

The same item can be in several libraries, connected with `owl:sameAs`. Each copy is changed on its own, so their data drift apart. The page "Locations" shows this now, and a window lets all copies have the best values. The [plugin's README](../../../plugins/locations/README.md) describes it for users. The plugin is `locations`.

## Decisions by the owner

- **A value that is linked with an authority file comes first,** before newer or more complete plain text.
- **Copies are compared field by field.** There is no "latest" item: one copy can have the newer place, and another the only publisher.
- **Copies never update by themselves,** because other people work with them.
- **Tags are not updated.** They belong to a library.
- **"Leave different" holds for all users,** and needs the right to change one of the copies.

## Which value is newer

`modified` of an item cannot tell this: in own libraries, tags, folders and relations change it too, and copying relates the original last. So the server notes for each field of each copy a checksum and a [version vector](https://en.wikipedia.org/wiki/Version_vector): how many changes of each copy this value takes into account.

- If the checksum of a value is another one, the number of its own copy grows.
- Copies with the same value share what they have seen.
- A value is newer than another one if its vector contains everything of the other, and more. If neither does, both were changed independently, and the user has to choose.

In a simulation with 40,000 invented histories, this was never wrong if changes were noticed at once. If they are noticed late, some independent changes look like one after the other, in 0.3 % of the cases. The time of the last change would have lost a newer value in 18 % of the clear cases.

The notes are in the table `locations_notes` of `app.db`. They are written after `LibraryChanged` for items with the relation and their direct neighbours, and again when the page is opened. They contain no content.

## Decided while building

- **A new copy starts with the present time as its number,** not with 1. After a snapshot was restored, its notes are deleted, and the other copies must not look as if they knew the restored values.
- **Different entries of the same authority file** are never decided by the program, also if one of them was linked later. They can be two persons.
- **Removed links:** if a copy has the same name without the link, and the user chooses it, the links are removed everywhere. Otherwise, links are added to the same names.
- **"Most complete" compares whole words,** so that volume 15 does not contain volume 5.
- **Another type** moves the values to its fields. What it has no field for goes to "Extra", as when items are copied.
- **An older value that the user chooses** counts as newer than all others from then on. A copy that could not be updated is therefore "outdated".
- **Undoing restores the notes too.** The client sends them back, as with merging. They are accepted only for copies that the user may change.
- **The shared code** for comparing, changing and undoing came from `duplicates` and is part of the plugin API now, because it works with its types. The table for comparisons is in `references`. The window for merging therefore shows links too.
