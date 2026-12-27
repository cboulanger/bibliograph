"""What to ask a database for to find the records of an item."""

import re

from bibliograph.plugin_api import FoundItem, Item, ItemSource, Schema, WorkId, work_id

LIMIT = 10
"""Records of one database"""
_TAG = re.compile(r"</?(?:i|b|sub|sup|sc|span)>")
"""Tags that Zotero knows in titles"""
_YEAR = re.compile(r"[0-9]{4}")


def value(item: Item, schema: Schema, base: str) -> str:
    """What an item has in a general field such as the title."""
    return item.fields.get(schema.field_for(item.type, base) or "", "")


def plain(title: str) -> str:
    """A title without its tags."""
    return _TAG.sub("", title).strip()


def doi_of_item(item: Item, schema: Schema) -> str:
    """The DOI in lower case, or an empty text."""
    return (work_id(WorkId.DOI, value(item, schema, "DOI")) or "").partition(":")[2]


def isbns_of(text: str) -> list[str]:
    """The ISBNs in a field, with 13 digits each."""
    whole = work_id(WorkId.ISBN, text)
    found = [whole] if whole else [work_id(WorkId.ISBN, part) for part in re.split(r"[\s,;]", text)]
    return list(dict.fromkeys(each.partition(":")[2] for each in found if each))


def queries_for(item: Item, schema: Schema) -> list[str]:
    """Texts to search for, the best first. Ask for the next one only if nothing was found.

    Title, first name and year are used only if there is no identifier: a database that does not know the DOI would
    otherwise answer with other publications.
    """
    doi = doi_of_item(item, schema)
    # The ISBN of a chapter is that of the book
    isbns = [] if schema.field_for(item.type, "publicationTitle") else isbns_of(value(item, schema, "ISBN"))
    if doi or isbns:
        return [each for each in (doi, *isbns[:1]) if each]
    title = plain(value(item, schema, "title"))
    if not title:
        return []
    name = item.creators[0].family if item.creators else ""
    year = _YEAR.search(value(item, schema, "date"))
    texts = [" ".join(filter(None, [title, name, year.group() if year else ""])), " ".join(filter(None, [title, name]))]
    return list(dict.fromkeys(text[:1000] for text in texts))


def search(source: ItemSource, item: Item, schema: Schema) -> tuple[list[FoundItem], bool]:
    """The records that could describe the item, and whether it is certainly the first one: the only one with its DOI."""
    doi = doi_of_item(item, schema)
    for text in queries_for(item, schema):
        page = source.search(text, 0, LIMIT)
        records = [found for found in page.items if found.record]
        if records:
            same = [found for found in records if doi and _doi(found) == doi]
            return records, len(records) == 1 and page.total == 1 and bool(same)
    return [], False


def _doi(found: FoundItem) -> str:
    return (work_id(WorkId.DOI, found.item.fields.get("DOI", "")) or "").partition(":")[2]
