# Copying items to other libraries by dragging

Items could be dropped only in the open library, and nothing showed where a drop was possible except a small picture at the pointer. Christian asked for copying between libraries by dragging, a highlighted target everywhere, and the relation `owl:sameAs` that Zotero adds to copies.

## What was built

- **Items can be dropped on other libraries and their folders** in the sidebar. This copies them, with the same job as "Paste" of the plugin `clipboard`.
- **The core highlights the target,** for all widgets that are `droppable`, see [Working with table, editor and folders](../../development/plugin-development.md#working-with-table-editor-and-folders).
- **Each copy and its original are related to each other** with `owl:sameAs`, also after "Paste".

## Decisions

- **The relation is stored at both items,** and each points to the other. At first only the copy had it, as in Zotero between groups; Christian asked for both on 2026-12-29. Copies that were made before are not changed. "Locations" and "Linked from" show their relation from both sides anyway.
- **Without the right to change the original,** only the copy has the relation, and the user is not told. The same applies if the other system does not allow changes.
- **A copy does not take over relations to other copies** of its original, because those would not point back. "Locations" finds them through the original.
- **"Linked from" leaves out "is the same as"** if this item says the same, as for "is related to".
- **Only items get the relation,** not their notes and attachments, unlike in Zotero. Libraries in Zotero could not store it there if the original is somewhere else.
- **In Zotero libraries,** the relation goes to Zotero's own field if the original is in Zotero too, and otherwise to the note, because Zotero accepts only its own addresses in the field. Only new items use the field: Bibliograph cannot remove what is there, so a relation that users enter by hand stays in the note, and so does that of an original.
- **Between libraries, a drop always copies,** whatever keys are pressed. The pointer shows the plus sign.
- **`folders` does not copy itself.** It has the extension point `copying`, to which `clipboard` contributes. Without `clipboard`, other libraries accept no items.
- **A target is highlighted only if the drop changes something.** The open folder, a folder on itself or on one inside it, and libraries that the user cannot change are not.
- **An outline shows the target,** besides the state `dragover`, which only some appearances of the theme know.
- **One copying at a time:** while it runs, other libraries accept no items.

## Not included

- Copying the same item twice creates two copies. Zotero finds the first one through the relation and uses it again.
- Libraries do not open by themselves while something is held over them.
- Folders cannot be dragged to other libraries.
