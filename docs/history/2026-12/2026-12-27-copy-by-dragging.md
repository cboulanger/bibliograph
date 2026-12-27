# Copying items to other libraries by dragging

Items could be dropped only in the open library, and nothing showed where a drop was possible except a small picture at the pointer. Christian asked for copying between libraries by dragging, a highlighted target everywhere, and the relation `owl:sameAs` that Zotero adds to copies.

## What was built

- **Items can be dropped on other libraries and their folders** in the sidebar. This copies them, with the same job as "Paste" of the plugin `clipboard`.
- **The core highlights the target,** for all widgets that are `droppable`, see [Working with table, editor and folders](../../development/plugin-development.md#working-with-table-editor-and-folders).
- **Each copy is related to its original** with `owl:sameAs`, also after "Paste".

## Decisions

- **The relation is stored at the copy,** as Zotero does it between groups, because the user may be unable to change the library of the original. The page "Relations" of the original shows it under "Linked from".
- **Zotero prefers the user's personal library** as the place of the relation, also if that is the original. This was not taken over: copying never changes the original.
- **Only items get the relation,** not their notes and attachments, unlike in Zotero. Libraries in Zotero could not store it there if the original is somewhere else.
- **In Zotero libraries,** the relation goes to Zotero's own field if the original is in Zotero too, and otherwise to the note, because Zotero accepts only its own addresses in the field. Only new items use the field: Bibliograph cannot remove what is there, so a relation that users enter by hand stays in the note.
- **Between libraries, a drop always copies,** whatever keys are pressed. The pointer shows the plus sign.
- **`folders` does not copy itself.** It has the extension point `copying`, to which `clipboard` contributes. Without `clipboard`, other libraries accept no items.
- **A target is highlighted only if the drop changes something.** The open folder, a folder on itself or on one inside it, and libraries that the user cannot change are not.
- **An outline shows the target,** besides the state `dragover`, which only some appearances of the theme know.
- **One copying at a time:** while it runs, other libraries accept no items.

## Not included

- Copying the same item twice creates two copies. Zotero finds the first one through the relation and uses it again.
- Libraries do not open by themselves while something is held over them.
- Folders cannot be dragged to other libraries.
