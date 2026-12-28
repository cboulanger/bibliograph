"""What to ask a database for to find the records of an item."""

import re
from collections.abc import Iterator, Mapping, Sequence

from bibliograph.plugin_api import (
    Creator,
    FoundItem,
    FoundPage,
    Item,
    ItemSource,
    Schema,
    WantedWork,
    WorkId,
    work_id,
)
from reference_matching import Match, Work, main_title, match

LIMIT = 20
"""Records to ask one database for. Reviews of a book often come before the book"""
SHOWN = 10
"""Records of one database, the best ones"""
MAX_TITLE = 1000
MAX_NAME = 200
_TAG = re.compile(r"</?(?:i|b|sub|sup|sc|span)>")
"""Tags that Zotero knows in titles"""
_YEAR = re.compile(r"[0-9]{4}")
_NUMBER = re.compile(r"[0-9]+")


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


def identifiers_for(item: Item, schema: Schema) -> list[str]:
    """The DOI and an ISBN to search for, the best first. Ask for the next one only if nothing was found."""
    isbns = [] if _is_part(item.type, schema) else isbns_of(value(item, schema, "ISBN"))
    return [each for each in (doi_of_item(item, schema), *isbns[:1]) if each]


def can_search(item: Item, schema: Schema) -> bool:
    """Whether the item has something to search for."""
    return bool(identifiers_for(item, schema) or plain(value(item, schema, "title")))


def search(source: ItemSource, item: Item, schema: Schema) -> list[tuple[FoundItem, Match]]:
    """The records that could describe the item, those that fit best first.

    Title, author and year are used only if there is no identifier: a database that does not know the DOI would otherwise
    answer with other publications.
    """
    wanted = _work(item.type, item.fields, item.creators, schema)
    identifiers = identifiers_for(item, schema)
    if identifiers:
        pages: Iterator[FoundPage] = (source.search(text, 0, LIMIT) for text in identifiers)
    elif wanted.title:
        pages = _pages_by_title(source, item.type, wanted)
    else:
        return []
    for page in pages:
        records = [found for found in page.items if found.record]
        if records:
            works = [
                _work(each.item.type or "", each.item.fields, each.item.creators or [], schema) for each in records
            ]
            fits = match(wanted, works, is_complete=page.total <= len(page.items))
            order = list(Match)
            return sorted(zip(records, fits, strict=True), key=lambda each: order.index(each[1]))[:SHOWN]
    return []


def _pages_by_title(source: ItemSource, kind: str, wanted: Work) -> Iterator[FoundPage]:
    title = wanted.title[:MAX_TITLE]
    if wanted.author:
        work = WantedWork(
            type=kind, title=title, main_title=main_title(title), author=wanted.author[:MAX_NAME], year=wanted.year
        )
        yield source.find_work(work, LIMIT)
    # The user looks at the records, so those that fit less are better than nothing
    yield source.search(f"{title} {wanted.author[:MAX_NAME]}".strip(), 0, LIMIT)


def _is_part(kind: str, schema: Schema) -> bool:
    return schema.field_for(kind, "publicationTitle") is not None


def _work(kind: str, fields: Mapping[str, str], creators: Sequence[Creator], schema: Schema) -> Work:
    """What is known about a publication. Records of services have the general names of the fields."""

    def text(base: str) -> str:
        return fields.get(schema.field_for(kind, base) or base) or fields.get(base, "")

    is_part = _is_part(kind, schema)
    doi = work_id(WorkId.DOI, text("DOI"))
    # The ISBN of a chapter is that of the book
    isbns = [] if is_part else [f"isbn:{isbn}" for isbn in isbns_of(text("ISBN"))]
    year = _YEAR.search(text("date"))
    page = _NUMBER.search(text("pages"))
    return Work(
        ids=tuple(filter(None, [doi, *isbns])),
        title=plain(text("title")),
        author=creators[0].family if creators else "",
        year=year.group() if year else "",
        is_part=is_part,
        container=text("publicationTitle") if is_part else "",
        volume=text("volume"),
        first_page=page.group() if page else "",
    )
