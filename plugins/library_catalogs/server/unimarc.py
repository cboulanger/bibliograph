"""Turns records in UNIMARC into items, see https://www.ifla.org/publications/unimarc-formats-and-related-documentation/."""

from bibliograph.plugin_api import Creator, ItemChange, doi_of, issn_pid
from sru_marc import Field, Record

from .marc import MAX_NAME, MAX_TAGS, OTHER_ROLE, plain_date

PERSONS = ("700", "701", "702")
ORGANIZATIONS = ("710", "711", "712")
ROLES: dict[str, str | None] = {
    "010": "author",  # Adapted by
    "070": "author",
    "340": "editor",
    "650": None,  # Publisher
    "651": None,
    "730": "translator",
    "440": "artist",
    "040": "artist",
    "180": "cartographer",
    "230": "composer",
    "300": "director",
    "590": "performer",
    # People who have only to do with the copy, the print or the defence of a thesis
    "160": None,
    "295": None,
    "310": None,
    "320": None,
    "390": None,
    "555": None,
    "610": None,
    "723": None,
    "727": None,
    "956": None,
    "958": None,
}
"""By the code in $4. None: not named in the item"""
TYPES = {
    "b": "manuscript",
    "e": "map",
    "f": "map",
    "g": "videoRecording",
    "i": "audioRecording",
    "j": "audioRecording",
    "k": "artwork",
    "l": "computerProgram",
}
"""By the kind of material in the leader. Everything else is a text"""
DATE_WORDS = ("cop.", "DL", "impr.", "C")
"""What can stand before a year: copyright, deposit, print"""


def convert(record: Record, catalog: str) -> ItemChange:
    """An item with the names as in the catalogue."""
    kind = _kind(record)
    published = next((each for each in record.fields("210", "214") if each.second in " 0"), None)
    published = published or next(record.fields("210", "214"), None) or Field("210")
    fields = {
        "title": _title(record),
        # The coded year is there even if the printed one is missing
        "date": _date(published.get("d")) or record.text("100", "a")[9:13].strip(),
        "place": "; ".join(place.strip("[]") for place in published.all("a")[:3]),
        "publisher": "; ".join(name.strip("[]") for name in published.all("c")[:3]),
        "edition": record.text("205", "a"),
        "ISBN": " ".join(dict.fromkeys(isbn.split()[0] for isbn in record.texts("010", "a"))),
        "ISSN": record.text("011", "a"),
        "DOI": next((doi for text in record.texts("017", "a") if (doi := doi_of(text))), ""),
        "abstractNote": record.text("330", "a"),
        "language": record.text("101", "a"),
        "libraryCatalog": catalog,
    }
    pids: dict[str, list[str]] = {}
    if kind in ("journalArticle", "bookSection"):
        host = next(record.fields("463", "464", "461"), Field("463"))
        fields["publicationTitle"] = host.get("t")
        fields["volume"] = host.get("v")
        fields["pages"] = host.get("p")
        if kind == "journalArticle":
            fields["ISSN"] = host.get("x")
            journal = issn_pid(host.get("x"))
            pids = {"publicationTitle": [journal]} if journal else {}
        else:
            fields["ISBN"] = host.get("y") or fields["ISBN"]
    else:
        series = next(record.fields("225", "410"), Field("225"))
        fields["series"] = series.get("a") or series.get("t")
        fields["seriesNumber"] = series.get("v")
        fields["numPages"] = _pages(record.text("215", "a"))
    if kind == "thesis":
        fields["thesisType"] = record.text("328", "b") or record.text("328", "a")
        fields["university"] = record.text("328", "e")
        fields["date"] = record.text("328", "d") or fields["date"]
        if fields["university"]:
            fields["publisher"] = ""
    return ItemChange(
        type=kind,
        fields={name: text for name, text in fields.items() if text},
        pids={name: pid for name, pid in pids.items() if fields.get(name)},
        creators=_creators(record),
        tags=list(dict.fromkeys(record.texts("606", "a")))[:MAX_TAGS],
    )


def _kind(record: Record) -> str:
    form, level = record.leader[6:7], record.leader[7:8]
    if form in TYPES:
        return TYPES[form]
    if any(record.fields("328")):
        return "thesis"
    if level == "a":
        host = next(record.fields("463", "464", "461"), None)
        return "journalArticle" if host and host.get("x") else "bookSection"
    return "book"


def _title(record: Record) -> str:
    title = next(record.fields("200"), Field("200"))
    # A second $a is another work in the same volume
    text = title.get("a").strip()
    for code, part in title.parts:
        if code == "e":
            text += f": {part}" if not text.endswith(("?", "!")) else f" {part}"
        elif code in "hi":
            text += f". {part}"
    return text


def _date(printed: str) -> str:
    """The date without what stands before it, for example "2016" for "cop. 2016"."""
    date = printed.strip()
    for word in DATE_WORDS:
        rest = date.removeprefix(word).strip()
        if rest != date and rest[:4].isdecimal():
            date = rest
    return plain_date(date)


def _pages(extent: str) -> str:
    """The last number before "p.", for example 486 for "1 vol. (XII-486 p.)"."""
    before, mark, _ = extent.partition(" p")
    numbers = "".join(character if character.isdecimal() else " " for character in before).split()
    return numbers[-1] if mark and numbers else ""


def _creators(record: Record) -> list[Creator]:
    creators = []
    for each in record.fields(*PERSONS, *ORGANIZATIONS):
        name = each.get("a")[:MAX_NAME]
        role = _role(each)
        if not name or role is None:
            continue
        if each.tag in PERSONS:
            creators.append(Creator(role=role, family=name, given=each.get("b")[:MAX_NAME] or None))
        else:
            creators.append(Creator(role=role, family=". ".join([name, *each.all("b")[:1]])))
    # A person with several roles is named once for each
    return list({(each.role, each.family, each.given): each for each in reversed(creators)}.values())[::-1]


def _role(name: Field) -> str | None:
    codes = name.all("4")
    known = [ROLES[code] for code in codes if code in ROLES]
    named = next((role for role in known if role), None)
    if named or (known and len(known) == len(codes)):
        return named
    # The first ones are responsible for the work, 702 and 712 for a part of it
    return OTHER_ROLE if codes or name.tag.endswith("2") else "author"
