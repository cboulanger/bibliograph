"""Notes in files that have a field for them."""

from collections.abc import Sequence

from bibliograph.plugin_api import ItemChange, Schema, new_key, note_from_text

NOTE = "note"
SEPARATOR = "\n\n"
"""Between the notes of an item"""


def join(notes: Sequence[str]) -> str:
    """All notes of an item as one text."""
    return SEPARATOR.join(notes)


def with_note(item: ItemChange, text: str, schema: Schema) -> list[ItemChange]:
    """The new item, and the note that belongs to it if there is a text."""
    if not text.strip() or NOTE not in schema.types:
        return [item]
    item.key = item.key or new_key()
    return [item, ItemChange(type=NOTE, parent=item.key, fields={NOTE: note_from_text(text)})]
