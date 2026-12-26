"""Turns records in MARC 21 into items, see https://www.loc.gov/marc/bibliographic/."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from xml.etree import ElementTree

from bibliograph.plugin_api import Creator, ItemChange, doi_of, gnd_pid, issn_pid, orcid_pid, split_name

PERSON = ("100", "700")
ORGANIZATION = ("110", "710", "111", "711")
# Codes in $4, and words in $e, of which only the beginning counts
ROLES = {
    "aut": "author",
    "cre": "author",
    "edt": "editor",
    "hrsg": "editor",
    "red": "editor",
    "trl": "translator",
    "art": "artist",
    "ctg": "cartographer",
    "prf": "performer",
    "cmp": "composer",
    "drt": "director",
}
WORDS = {
    "verf": "author",
    "author": "author",
    "aut": "author",
    "hrsg": "editor",
    "herausg": "editor",
    "ed": "editor",
    "übers": "translator",
    "transl": "translator",
}
OTHER_ROLE = "contributor"
MAX_TAGS = 30
MAX_NAME = 500
"""Longer names are mistakes"""
# These enclose words that are ignored when titles are sorted
NO_SORT = str.maketrans("", "", "\x88\x89\x98\x9c¬")


@dataclass
class Field:
    """A field with its parts."""

    tag: str
    first: str
    """First indicator"""
    second: str
    parts: list[tuple[str, str]] = field(default_factory=list)

    def all(self, code: str) -> list[str]:
        """All parts with a code."""
        return [text for name, text in self.parts if name == code]

    def get(self, code: str) -> str:
        """The first part with a code, or nothing."""
        return next(iter(self.all(code)), "")


class Record:
    """A record, read from MARCXML."""

    def __init__(self, element: ElementTree.Element):
        self.leader = ""
        self._control: dict[str, str] = {}
        self._fields: list[Field] = []
        for child in element:
            name = child.tag.rpartition("}")[2]
            tag = child.get("tag", "")
            if name == "leader":
                self.leader = child.text or ""
            elif name == "controlfield":
                self._control[tag] = child.text or ""
            elif name == "datafield":
                parts = [(part.get("code", ""), _clean(part.text or "")) for part in child]
                found = Field(tag, child.get("ind1", " "), child.get("ind2", " "), [part for part in parts if part[1]])
                self._fields.append(found)

    @property
    def id(self) -> str:
        """Number in the catalogue."""
        return self._control.get("001", "").strip()

    def control(self, tag: str) -> str:
        """A field without parts."""
        return self._control.get(tag, "")

    def fields(self, *tags: str) -> Iterator[Field]:
        """All fields with these tags, in their order."""
        return (each for each in self._fields if each.tag in tags)

    def text(self, tag: str, code: str) -> str:
        """The first part with a code in fields with a tag, or nothing."""
        return next((each.get(code) for each in self.fields(tag) if each.get(code)), "")


def convert(record: Record, catalog: str) -> ItemChange:
    """An item with the names as in the catalogue, and with their identifiers in the GND."""
    kind = _kind(record)
    published = next((each for each in record.fields("264") if each.second == "1"), None)
    published = published or next(record.fields("260", "264"), None) or Field("264", " ", " ")
    date = published.get("c") or record.control("008")[7:11].strip()
    fields = {
        "title": _title(record),
        "date": _trimmed(date).strip("[]©").strip(),
        "place": "; ".join(_trimmed(place).strip("[]") for place in published.all("a")[:3]),
        "publisher": "; ".join(_trimmed(name).strip("[]") for name in published.all("b")[:3]),
        "edition": _trimmed(record.text("250", "a")),
        "ISBN": " ".join(dict.fromkeys(each.get("a").split()[0] for each in record.fields("020") if each.get("a"))),
        "ISSN": record.text("022", "a"),
        "DOI": next((doi for each in record.fields("024") if (doi := doi_of(each.get("a")))), ""),
        "abstractNote": record.text("520", "a"),
        "language": record.text("041", "a") or record.control("008")[35:38].strip(" |"),
        "libraryCatalog": catalog,
    }
    pids: dict[str, list[str]] = {}
    if kind in ("journalArticle", "bookSection"):
        pids |= _add_host(record, kind, fields)
    else:
        fields["numPages"] = _pages(record.text("300", "a"))
        series = next(record.fields("490", "830"), Field("490", " ", " "))
        fields["series"] = _trimmed(series.get("a"))
        fields["seriesNumber"] = _trimmed(series.get("v"))
    if kind == "thesis":
        fields["thesisType"] = record.text("502", "b") or record.text("502", "a")
        fields["university"] = record.text("502", "c")
        fields["date"] = record.text("502", "d") or fields["date"]
        if fields["university"]:
            fields["publisher"] = ""
    return ItemChange(
        type=kind,
        fields={name: text for name, text in fields.items() if text},
        pids={name: pid for name, pid in pids.items() if fields.get(name)},
        creators=_creators(record),
        tags=_tags(record),
    )


def _kind(record: Record) -> str:
    form, level = record.leader[6:7], record.leader[7:8]
    if any(record.fields("502")):
        return "thesis"
    if form in "ef" and form:
        return "map"
    if form in "ij" and form:
        return "audioRecording"
    if form == "g":
        return "videoRecording"
    if form == "m":
        return "computerProgram"
    if form in "tdp" and form:
        return "manuscript"
    if form in "kr" and form:
        return "artwork"
    if level in ("a", "b"):
        host = next(record.fields("773"), None)
        return "journalArticle" if host and (host.get("x") or level == "b") else "bookSection"
    return "book"


def _title(record: Record) -> str:
    title = next(record.fields("245"), Field("245", " ", " "))
    main, rest = _trimmed(title.get("a")), _trimmed(title.get("b"))
    if rest:
        main = f"{main}{'' if main.endswith(('?', '!')) else ':'} {rest}"
    parts = [_trimmed(text) for code, text in title.parts if code in "np"]
    return ". ".join(filter(None, [main, *parts]))


def _add_host(record: Record, kind: str, fields: dict[str, str]) -> dict[str, list[str]]:
    """Add the journal or book in which something has appeared."""
    host = next(record.fields("773"), Field("773", " ", " "))
    fields["publicationTitle"] = _trimmed(host.get("t") or host.get("a"))
    if kind == "journalArticle":
        fields["ISSN"] = host.get("x")
    else:
        fields["ISBN"] = host.get("z") or fields["ISBN"]
    # German libraries write volume, year, issue and pages into fields of their own
    details = next(record.fields("952", "773"), None)
    for detail in record.fields("952"):
        fields["volume"], fields["issue"] = detail.get("d"), detail.get("e")
        fields["pages"] = detail.get("h")
        break
    else:
        for text in details.all("g") if details else ():
            for part in text.split(","):
                name, colon, value = part.strip().partition(":")
                target = {"volume": "volume", "number": "issue", "pages": "pages"}.get(name.strip().lower())
                if colon and target:
                    fields[target] = value.strip()
    journal = issn_pid(fields["ISSN"]) if kind == "journalArticle" else None
    return {"publicationTitle": [journal]} if journal else {}


def _creators(record: Record) -> list[Creator]:
    creators = []
    for each in record.fields(*PERSON, *ORGANIZATION):
        # Second indicator 2: a work that is contained in this one
        name = _trimmed(each.get("a")[:MAX_NAME])
        if not name or each.second == "2" or each.get("t"):
            continue
        role = _role(each)
        if role is None:
            continue
        pids = _pids(each)
        if each.tag in PERSON:
            family, given = split_name(name) if "," in name else (name, None)
            family = " ".join(filter(None, [family, each.get("b")[:20]]))
            creators.append(Creator(role=role, family=family, given=given, pids=pids))
        else:
            units = [_trimmed(unit[:MAX_NAME]) for unit in each.all("b")[:1]]
            creators.append(Creator(role=role, family=". ".join([name, *units]), pids=pids))
    return list({(each.role, each.family, each.given): each for each in reversed(creators)}.values())[::-1]


def _role(name: Field) -> str | None:
    """The role, or None if the person has only to do with the copy or the defence of a thesis."""
    codes = [code.rpartition("/")[2] for code in name.all("4")]
    for code in codes:
        if code in ROLES:
            return ROLES[code]
    for word in name.all("e"):
        for start, role in WORDS.items():
            if word.lower().lstrip("[").startswith(start):
                return role
    if codes:
        ignored = {"dgg", "dgs", "ths", "opn", "fmo", "prv", "pbl", "isb", "oth", "wst", "his", "own", "prt"}
        return None if ignored.issuperset(codes) else OTHER_ROLE
    return "author" if name.tag.startswith("1") else OTHER_ROLE


def _pids(name: Field) -> list[str]:
    """The identifier in the GND, which most German records have, and the ORCID iD."""
    numbers = name.all("0") + name.all("1")
    in_gnd = (gnd_pid(number) for number in numbers if number.startswith("(DE-588)") or "d-nb.info/gnd/" in number)
    in_orcid = (orcid_pid(number.rpartition(")")[2]) for number in numbers)
    return [pid for pid in (next(filter(None, in_gnd), None), next(filter(None, in_orcid), None)) if pid]


def _tags(record: Record) -> list[str]:
    tags = [each.get("a") for each in record.fields("600", "610", "650", "651", "653", "689")]
    return list(dict.fromkeys(_trimmed(tag) for tag in tags if tag))[:MAX_TAGS]


def _pages(extent: str) -> str:
    """The first number, for example 321 for "XII, 321 S."."""
    digits = "".join(character if character.isdecimal() else " " for character in extent).split()
    return digits[0] if digits else ""


def _clean(text: str) -> str:
    return " ".join(text.translate(NO_SORT).split())


def _trimmed(text: str) -> str:
    """Without the punctuation that separates the parts on a catalogue card."""
    text = text.rstrip(" /:;,=")
    # A full stop can belong to an abbreviation
    return text[:-1] if text.endswith(".") and len(text) > 5 and text[-3:-1].isalpha() and " " in text else text
