# Tags as badges

The editor shows each tag as a badge with a button to delete it, and a field below adds tags. Before, the tags were lines in a text area.

## Decisions

- **Every change is saved at once,** like adding or removing a person. Pressing Enter or leaving the field adds what the user has typed, so no tag gets lost when another item is selected.
- **Commas do not separate tags,** because tags from other systems contain them, for example "Weber, Max". So tags are added one by one, and a list with several lines can no longer be pasted.
- **Viewers see badges without the button and the field,** instead of a disabled field with gray text.
- **A tag wider than the column is cut off,** and its tooltip shows all of it.
- **The badges are widgets of `references`.** `qx.ui.form.Tag` has the same look, but passes all clicks on to its parent, so it cannot contain a button.
