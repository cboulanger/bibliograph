"""Turns items into CSL-JSON, the form that citation styles work with.

See https://docs.citationstyles.org/en/stable/specification.html. Several plugins use it, and it works on the types of the
plugin API, so it belongs to that.
"""

from collections.abc import Mapping, Sequence

from bibliograph.library_api import Creator, Item, Schema

CslValue = str | list[dict[str, str]] | dict[str, list[list[int]] | str]
CslItem = dict[str, CslValue]

TYPES = {
    "artwork": "graphic",
    "audioRecording": "song",
    "bill": "bill",
    "blogPost": "post-weblog",
    "book": "book",
    "bookSection": "chapter",
    "case": "legal_case",
    "computerProgram": "software",
    "conferencePaper": "paper-conference",
    "dataset": "dataset",
    "dictionaryEntry": "entry-dictionary",
    "document": "document",
    "email": "personal_communication",
    "encyclopediaArticle": "entry-encyclopedia",
    "film": "motion_picture",
    "forumPost": "post",
    "hearing": "hearing",
    "instantMessage": "personal_communication",
    "interview": "interview",
    "journalArticle": "article-journal",
    "letter": "personal_communication",
    "magazineArticle": "article-magazine",
    "manuscript": "manuscript",
    "map": "map",
    "newspaperArticle": "article-newspaper",
    "patent": "patent",
    "podcast": "broadcast",
    "preprint": "article",
    "presentation": "speech",
    "radioBroadcast": "broadcast",
    "report": "report",
    "standard": "standard",
    "statute": "legislation",
    "thesis": "thesis",
    "tvBroadcast": "broadcast",
    "videoRecording": "motion_picture",
    "webpage": "webpage",
}
OTHER_TYPE = "document"

# General fields. The special ones of a type, such as `bookTitle`, follow from the schema
FIELDS = {
    "title": "title",
    "shortTitle": "title-short",
    "publicationTitle": "container-title",
    "journalAbbreviation": "container-title-short",
    "series": "collection-title",
    "seriesNumber": "collection-number",
    "volume": "volume",
    "issue": "issue",
    "number": "number",
    "edition": "edition",
    "pages": "page",
    "numPages": "number-of-pages",
    "numberOfVolumes": "number-of-volumes",
    "publisher": "publisher",
    "place": "publisher-place",
    "originalPublisher": "original-publisher",
    "originalPlace": "original-publisher-place",
    "conferenceName": "event",
    "eventPlace": "event-place",
    "authority": "authority",
    "type": "genre",
    "medium": "medium",
    "artworkSize": "dimensions",
    "runningTime": "dimensions",
    "archive": "archive",
    "archiveLocation": "archive_location",
    "callNumber": "call-number",
    "section": "section",
    "status": "status",
    "versionNumber": "version",
    "DOI": "DOI",
    "ISBN": "ISBN",
    "ISSN": "ISSN",
    "PMID": "PMID",
    "PMCID": "PMCID",
    "url": "URL",
    "language": "language",
    "abstractNote": "abstract",
}
DATES = {"date": "issued", "accessDate": "accessed", "originalDate": "original-date"}
NO_DATE = ("n.d.", "nd", "o.j.", "s.a.", "s.d.")
"""The style has its own words for this"""
ROLES = {
    "editor": "editor",
    "translator": "translator",
    "seriesEditor": "collection-editor",
    "bookAuthor": "container-author",
    "interviewer": "interviewer",
    "recipient": "recipient",
    "composer": "composer",
    "reviewedAuthor": "original-author",
}


def to_csl(item: Item, schema: Schema, key: str) -> CslItem:
    """The item in CSL-JSON, with the names as printed.

    Args:
        item: An item of a library with this schema
        schema: Types and fields of the library
        key: ID of the result
    """
    result: CslItem = {"id": key, "type": TYPES.get(item.type, OTHER_TYPE)}
    for name, text in item.fields.items():
        info = schema.fields.get(name)
        general = (info.base if info else None) or name
        if general in DATES:
            if text.casefold().replace(" ", "") not in NO_DATE:
                result[DATES[general]] = date_of(text)
        elif general in FIELDS:
            result.setdefault(FIELDS[general], text)
    if item.type in schema.types:
        for role, names in names_by_role(item.creators, schema.types[item.type].creators[:1]).items():
            result[role] = names
    return result


def names_by_role(creators: Sequence[Creator], main: Sequence[str]) -> Mapping[str, list[dict[str, str]]]:
    """The names by their role in citation styles.

    Args:
        creators: Persons and organisations of an item
        main: The most important role of the type, such as the director of a film. It counts as author
    """
    result: dict[str, list[dict[str, str]]] = {}
    for creator in creators:
        role = "author" if creator.role in main else ROLES.get(creator.role)
        if role is None:
            continue
        name = {"family": creator.family, "given": creator.given or ""}
        # The engine treats a name with one part correctly only if the other is missing
        result.setdefault(role, []).append({part: text for part, text in name.items() if text})
    return result


def date_of(text: str) -> dict[str, list[list[int]] | str]:
    """A date as printed, for example `2001-04-05`, `1808/1810`, `ca. 1920` or `n.d.`."""
    ends = [_parts(end) for end in text.split("/")]
    if len(ends) <= 2 and all(ends):
        return {"date-parts": ends}
    numbers = "".join(character if character in "0123456789" else " " for character in text).split()
    year = next((number for number in numbers if len(number) == 4), None)
    # Styles sort and shorten by year, so it is worth more than the exact words
    return {"date-parts": [[int(year)]]} if year else {"literal": text}


def _parts(text: str) -> list[int]:
    """Year, month and day of a date in ISO format, or nothing."""
    parts = text.strip().split("T")[0].split(" ")[0].split("-")
    if len(parts) > 3 or not all(part.isascii() and part.isdecimal() and len(part) in (2, 4) for part in parts):
        return []
    numbers = [int(part) for part in parts]
    if (
        len(parts[0]) != 4
        or not all(1 <= month <= 12 for month in numbers[1:2])
        or any(not 1 <= day <= 31 for day in numbers[2:])
    ):
        return []
    return numbers
