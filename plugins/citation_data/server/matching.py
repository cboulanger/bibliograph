"""Recognizes the publications of a service among the items of a library."""

import re
from collections.abc import Callable, Iterable, Sequence
from itertools import batched

from bibliograph.plugin_api import (
    Item,
    ItemQuery,
    LibraryContent,
    Schema,
    WorkId,
    one_line,
    short_list,
    work_id,
    work_ids,
)

BATCH_SIZE = 500
_EXTRA = {"DOI": WorkId.DOI, "PMID": WorkId.PMID, "ISBN": WorkId.ISBN, "QID": WorkId.WIKIDATA}
"""Lines of the field `extra`, such as `PMID: 123`. Several extensions of Zotero write them"""
_YEAR = re.compile(r"[0-9]{4}")


def ids_of(item: Item, schema: Schema) -> list[str]:
    """The identifiers of the publication that an item describes."""
    fields = item.fields
    found = [work_id(WorkId.DOI, fields.get("DOI", "")), work_id(WorkId.DOI, fields.get("url", ""))]
    found.append(work_id(WorkId.PMID, fields.get("PMID", "")))
    numbers = [fields.get("ISBN", "")]
    for line in fields.get("extra", "").splitlines():
        name, colon, value = line.partition(":")
        kind = _EXTRA.get(name.strip().upper()) if colon else None
        if kind is WorkId.ISBN:
            numbers.append(value)
        elif kind:
            found.append(work_id(kind, value))
    # The ISBN of a chapter is that of the book
    if not schema.field_for(item.type, "publicationTitle"):
        for text in numbers:
            whole = work_id(WorkId.ISBN, text)
            found += [whole] if whole else [work_id(WorkId.ISBN, part) for part in re.split(r"[\s,;]", text)]
    return work_ids(found)


def label_of(item: Item, schema: Schema) -> str:
    """An item in one line, for example `Smith (1990): Title`."""

    def value(base: str) -> str:
        return item.fields.get(schema.field_for(item.type, base) or "", "")

    names = [creator.family for creator in item.creators if creator.role == item.creators[0].role]
    year = _YEAR.search(value("date"))
    return one_line(short_list(names, ", "), year.group() if year else "", value("title"))


class Known:
    """The items of a library, by the identifiers of their publications."""

    def __init__(self, content: LibraryContent, check: Callable[[], None]):
        """
        Args:
            content: The library
            check: Called again and again. It can raise an error to stop
        """
        self._content = content
        self._keys: dict[str, str] = {}
        for keys in batched(content.find_keys(ItemQuery()), BATCH_SIZE, strict=False):
            check()
            for item in content.get(keys):
                for identifier in ids_of(item, content.schema):
                    self._keys.setdefault(identifier, item.key)

    def find(self, identifiers: Iterable[str]) -> str | None:
        """The key of the item with one of these identifiers. If several items have it, the first one."""
        return next((self._keys[each] for each in identifiers if each in self._keys), None)

    def items(self, keys: Sequence[str]) -> dict[str, Item]:
        """Items by key."""
        return {item.key: item for part in batched(keys, BATCH_SIZE, strict=False) for item in self._content.get(part)}
