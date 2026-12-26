"""RIS files, which most reference managers and library catalogues can read and write."""

import re
from collections.abc import Iterator, Mapping, Sequence

from bibliograph.plugin_api import Creator, FileContent, FileFormat, Item, ItemChange, Schema
from pydantic import ValidationError

ITEM_TYPES = {
    "ABST": "journalArticle",
    "ADVS": "film",
    "ART": "artwork",
    "BILL": "bill",
    "BLOG": "blogPost",
    "BOOK": "book",
    "CASE": "case",
    "CHAP": "bookSection",
    "COMP": "computerProgram",
    "CONF": "conferencePaper",
    "CPAPER": "conferencePaper",
    "DATA": "dataset",
    "DICT": "dictionaryEntry",
    "EBOOK": "book",
    "ECHAP": "bookSection",
    "EDBOOK": "book",
    "EJOUR": "journalArticle",
    "ELEC": "webpage",
    "ENCYC": "encyclopediaArticle",
    "GEN": "document",
    "HEAR": "hearing",
    "ICOMM": "email",
    "INPR": "journalArticle",
    "JFULL": "journalArticle",
    "JOUR": "journalArticle",
    "MANSCPT": "manuscript",
    "MAP": "map",
    "MGZN": "magazineArticle",
    "MPCT": "film",
    "NEWS": "newspaperArticle",
    "PAMP": "manuscript",
    "PAT": "patent",
    "PCOMM": "letter",
    "RPRT": "report",
    "SER": "book",
    "SLIDE": "presentation",
    "SOUND": "audioRecording",
    "STAND": "standard",
    "STAT": "statute",
    "THES": "thesis",
    "UNPB": "manuscript",
    "VIDEO": "videoRecording",
    "WEB": "webpage",
}

RIS_TYPES = {
    **{item_type: ris for ris, item_type in reversed(ITEM_TYPES.items())},
    "journalArticle": "JOUR",
    "film": "MPCT",
    "conferencePaper": "CONF",
    "manuscript": "UNPB",
    "webpage": "ELEC",
}

FIELDS = {
    "AB": ("abstractNote",),
    "AN": ("archiveLocation",),
    "BT": ("publicationTitle", "title"),
    "CN": ("callNumber",),
    "CY": ("place",),
    "DA": ("date",),
    "DO": ("DOI",),
    "DP": ("libraryCatalog",),
    "ET": ("edition",),
    "ID": ("citationKey",),
    "IS": ("issue", "number", "seriesNumber"),
    "J2": ("journalAbbreviation",),
    "JA": ("journalAbbreviation",),
    "JF": ("publicationTitle",),
    "JO": ("publicationTitle", "journalAbbreviation"),
    "L1": (),
    "LA": ("language",),
    "M3": ("type",),
    "N2": ("abstractNote",),
    "NV": ("numberOfVolumes",),
    "PB": ("publisher",),
    "PP": ("place",),
    "ST": ("shortTitle",),
    "T1": ("title",),
    "T2": ("publicationTitle", "series", "seriesTitle"),
    "T3": ("series", "seriesTitle"),
    "TI": ("title",),
    "UR": ("url",),
    "VL": ("volume", "seriesNumber"),
    "Y2": ("accessDate",),
}
"""Our fields by RIS tags. The first one that the type has and that is still empty is used"""

WRITTEN = {
    "title": "TI",
    "publicationTitle": "T2",
    "abstractNote": "AB",
    "accessDate": "Y2",
    "callNumber": "CN",
    "citationKey": "ID",
    "DOI": "DO",
    "edition": "ET",
    "journalAbbreviation": "J2",
    "language": "LA",
    "libraryCatalog": "DP",
    "number": "IS",
    "issue": "IS",
    "numberOfVolumes": "NV",
    "place": "CY",
    "publisher": "PB",
    "series": "T3",
    "seriesTitle": "T3",
    "shortTitle": "ST",
    "type": "M3",
    "url": "UR",
    "volume": "VL",
    "extra": "N1",
    "ISBN": "SN",
    "ISSN": "SN",
}

ROLES = {"AU": "", "A1": "", "A2": "editor", "ED": "editor", "A3": "seriesEditor", "A4": "translator"}
"""An empty role is the main one of the type"""

_LINE = re.compile(r"([A-Z][A-Z0-9]) {1,3}-(?: |$)(.*)")
_ISO_DATE = re.compile(r"(\d{4})(?:-(\d\d))?(?:-(\d\d))?")
_RIS_DATE = re.compile(r"(\d{4})/(\d\d)?/?(\d\d)?/?(.*)")
_PAGES = re.compile(r"([^-–]+)[-–]([^-–]+)")


class RIS(FileFormat):
    """See the description of the module."""

    id = "ris"
    label = "RIS"
    extensions = (".ris",)
    media_type = "application/x-research-info-systems"

    def recognizes(self, text: str) -> bool:
        """Whether the first line with text is the type of an entry."""
        first = next((line for line in text[:1000].lstrip("\ufeff").splitlines() if line.strip()), "")
        return first.startswith("TY  -")

    def read(self, text: str, schema: Schema) -> FileContent:
        """Read all entries."""
        items: list[ItemChange] = []
        problems: list[str] = []
        for number, lines in _entries(text):
            try:
                items.append(_read_item(lines, schema))
            except ValidationError as error:
                problems.append(f"Line {number}: {error.errors()[0]['msg']}")
        return FileContent(items=items, problems=problems)

    def write(self, items: Sequence[Item], schema: Schema, notes: Mapping[str, Sequence[str]], library: str) -> str:
        """Write all items."""
        return "".join(
            "".join(
                f"{tag}  - {' '.join(value.split())}\r\n"
                for tag, value in _write_item(item, schema, notes.get(item.key, ()))
            )
            + "\r\n"
            for item in items
        )


def _entries(text: str) -> Iterator[tuple[int, list[tuple[str, str]]]]:
    """The lines of each entry, with the number of its first line."""
    lines: list[tuple[str, str]] = []
    start = 0
    for number, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        found = _LINE.fullmatch(line.rstrip())
        if found is None:
            if lines and line.strip():
                # A long value continues in the next line
                lines[-1] = (lines[-1][0], f"{lines[-1][1]} {line.strip()}")
            continue
        tag, value = found[1], found[2].strip()
        if tag in ("TY", "ER") and lines:
            yield start, lines
            lines = []
        if tag == "TY":
            start = number
        if tag == "TY" or (lines and value):
            lines.append((tag, value))
    if lines:
        yield start, lines


def _read_item(lines: list[tuple[str, str]], schema: Schema) -> ItemChange:
    wanted = ITEM_TYPES.get(lines[0][1], "document")
    fitting = [wanted, "document", "book", *(name for name, info in schema.types.items() if info.creators)]
    item_type = next(name for name in fitting if name in schema.types)
    info = schema.types[item_type]
    fields: dict[str, str] = {}
    creators = []
    tags = []
    notes = []
    first_page = last_page = ""
    year = ""

    def store(tag: str, value: str) -> bool:
        for base in FIELDS.get(tag, ()):
            field = schema.field_for(item_type, base)
            if field and field not in fields:
                fields[field] = value
                return True
            if field and fields[field] == value:
                return True
        return False

    for tag, value in lines[1:]:
        match tag:
            case _ if tag in ROLES:
                role = ROLES[tag] if ROLES[tag] in info.creators else info.creators[0]
                family, _, given = (part.strip() for part in value.partition(","))
                creators.append(Creator(role=role, family=family or given, given=(given or None) if family else None))
            case "KW":
                tags.append(value)
            case "SP":
                first_page = value
            case "EP":
                last_page = value
            case "PY" | "Y1":
                year = _read_date(value)
            case "SN":
                names = ("ISSN", "ISBN") if item_type.endswith("Article") else ("ISBN", "ISSN")
                field = next((name for name in names if name in info.fields and name not in fields), None)
                if field:
                    fields[field] = value
            case "N1":
                notes.append(value)
            case "DA":
                store(tag, _read_date(value))
            case _:
                if not store(tag, value):
                    notes.append(f"{tag}: {value}")
    pages = schema.field_for(item_type, "pages")
    if pages and first_page:
        fields[pages] = f"{first_page}-{last_page}" if last_page and "-" not in first_page else first_page
    date = schema.field_for(item_type, "date")
    if date and year and date not in fields:
        fields[date] = year
    if notes and "extra" in info.fields:
        fields["extra"] = "\n".join(notes)
    return ItemChange(type=item_type, fields=fields, creators=creators, tags=tags)


def _read_date(value: str) -> str:
    """A date of the form `1999/05/01/Easter`, or as it is."""
    found = _RIS_DATE.fullmatch(value)
    if found is None:
        return value
    if found[4]:
        return " ".join(part for part in (found[4], found[1]) if part)
    return "-".join(part for part in found.groups()[:3] if part)


def _write_item(item: Item, schema: Schema, notes: Sequence[str]) -> Iterator[tuple[str, str]]:
    yield "TY", RIS_TYPES.get(item.type, "GEN")
    info = schema.types.get(item.type)
    main_role = next(iter(info.creators), "") if info else ""
    tags = {"editor": "A2", "seriesEditor": "A3", "translator": "A4"}
    for creator in item.creators:
        tag = "AU" if creator.role == main_role else tags.get(creator.role, "AU")
        yield tag, f"{creator.family}, {creator.given}" if creator.given else creator.family
    date = schema.field_for(item.type, "date")
    pages = schema.field_for(item.type, "pages")
    for field, text in item.fields.items():
        if field == date:
            found = _ISO_DATE.fullmatch(text)
            year = re.search(r"\d{4}", text)
            if year:
                yield "PY", year.group()
            yield "DA", "/".join(part or "" for part in found.groups()) if found and found[2] else text
        elif field == pages:
            both = _PAGES.fullmatch(text)
            yield "SP", both[1] if both else text
            if both:
                yield "EP", both[2]
        elif field == "extra":
            yield from (("N1", line) for line in text.split("\n") if line.strip())
        else:
            described = schema.fields.get(field)
            tag = WRITTEN.get(field) or WRITTEN.get((described.base if described else None) or "", "")
            yield tag or "N1", text if tag else f"{field}: {text}"
    yield from (("KW", tag) for tag in item.tags)
    yield from (("N1", note) for note in notes)
    yield "ER", ""
