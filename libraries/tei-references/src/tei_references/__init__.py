"""Reads references from TEI, as services such as GROBID return them.

The names of types and fields are those of Zotero, without the names that differ from type to type: the title of a journal
and of a collection is `publicationTitle`.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from xml.etree import ElementTree

__all__ = ["NoTei", "Person", "Reference", "parse", "references"]

RAW = "raw_reference"
EXTRA_IDS = {"PMID": "PMID", "PMCID": "PMCID", "arXiv": "arXiv"}
"""Identifiers without a field of their own, by the type in the TEI"""


class NoTei(ValueError):
    """This is no TEI, or no XML at all."""


@dataclass(frozen=True)
class Person:
    """A person or an organisation."""

    role: str
    """`author` or `editor`"""
    family: str
    """Of organisations, the whole name"""
    given: str = ""


@dataclass(frozen=True)
class Reference:
    """What a `biblStruct` says about a publication."""

    type: str
    """A guess from the structure, because the TEI does not name it"""
    fields: dict[str, str] = field(default_factory=dict)
    """Only those that are not empty"""
    people: list[Person] = field(default_factory=list)
    text: str = ""
    """As printed, if the service has added it"""
    number: str = ""
    """The attribute `n`, for example the number of the footnote"""

    @property
    def says_something(self) -> bool:
        """False for short forms such as "Ibid., p. 5", which name no publication."""
        return bool(self.people or self.fields.keys() - {"pages", "volume", "issue"})


def parse(content: bytes) -> ElementTree.Element:
    """Read a document.

    Raises:
        NoTei: If it is something else
    """
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as error:
        raise NoTei("This is not XML") from error
    if _name(root) not in ("TEI", "teiCorpus", "listBibl"):
        raise NoTei("This is not TEI")
    return root


def references(root: ElementTree.Element) -> list[Reference]:
    """The entries in the lists of references, in their order. The description of the document itself is not among them."""
    return [_reference(entry) for entry in _entries(root)]


def _entries(element: ElementTree.Element, is_in_list: bool = False) -> Iterator[ElementTree.Element]:
    name = _name(element)
    if name == "teiHeader":
        return
    if name == "biblStruct" and is_in_list:
        yield element
        return
    for child in element:
        yield from _entries(child, is_in_list or name == "listBibl")


def _reference(entry: ElementTree.Element) -> Reference:
    analytic = _child(entry, "analytic")
    monogr = _child(entry, "monogr")
    part_title = _title(analytic, "a")
    journal, book = _title(monogr, "j"), _title(monogr, "m")
    meeting = _child(monogr, "meeting")
    text = next((_text(note) for note in _children(entry, "note") if note.get("type") == RAW), "")

    if part_title and journal:
        kind = "journalArticle"
    elif part_title and book:
        kind = "bookSection" if meeting is None else "conferencePaper"
    elif part_title:
        kind = "conferencePaper" if meeting is not None else "document"
    elif book:
        kind = "book"
    else:
        kind = "document"
    fields = {
        "title": part_title or book or journal,
        "publicationTitle": (journal or book) if part_title else "",
        "conferenceName": _own_text(meeting),
        "series": _title(monogr, "s"),
        **_imprint(_child(monogr, "imprint")),
        **_identifiers(entry),
    }
    given = {name: value for name, value in fields.items() if value}
    people = [*_people(analytic, "author"), *_people(monogr, "author"), *_people(monogr, "editor")]
    reference = Reference(kind, given, list(dict.fromkeys(people)), text, entry.get("n", "").strip())
    if "title" not in given and text and reference.says_something:
        given["title"] = text
    return reference


def _title(parent: ElementTree.Element | None, level: str) -> str:
    """The title of a level. Titles in full come before short forms."""
    titles = [title for title in _children(parent, "title") if title.get("level", "a") == level]
    titles.sort(key=lambda title: title.get("type") == "abbrev")
    return next((text for text in map(_text, titles) if text), "")


def _imprint(imprint: ElementTree.Element | None) -> dict[str, str]:
    fields = {"publisher": _first(imprint, "publisher"), "place": _first(imprint, "pubPlace")}
    for date in _children(imprint, "date"):
        if date.get("type", "published") == "published":
            fields.setdefault("date", date.get("when", "").strip() or _text(date))
    for scope in _children(imprint, "biblScope"):
        name = {"volume": "volume", "issue": "issue", "page": "pages"}.get(scope.get("unit", ""))
        ends = [scope.get("from", "").strip(), scope.get("to", "").strip()]
        value = _text(scope) or "-".join(dict.fromkeys(end for end in ends if end))
        if name and value:
            fields.setdefault(name, value)
    return fields


def _identifiers(entry: ElementTree.Element) -> dict[str, str]:
    found: dict[str, str] = {}
    extra: list[str] = []
    for element in entry.iter():
        name = _name(element)
        if name == "idno":
            kind, value = element.get("type", ""), _text(element)
            if kind in ("DOI", "ISBN", "ISSN"):
                found.setdefault(kind, value)
            elif kind in EXTRA_IDS and value:
                extra.append(f"{EXTRA_IDS[kind]}: {value}")
        elif name == "ptr" and element.get("target", "").startswith(("http://", "https://")):
            found.setdefault("url", element.get("target", ""))
    return {**found, "extra": "\n".join(dict.fromkeys(extra))}


def _people(parent: ElementTree.Element | None, role: str) -> Iterator[Person]:
    for element in _children(parent, role):
        name = _child(element, "persName")
        family = _first(name, "surname")
        given = " ".join(filter(None, map(_text, _children(name, "forename"))))
        if name is not None:
            whole = Person(role, family or given or _text(name), given if family else "")
        else:
            whole = Person(role, _first(element, "orgName") or _own_text(element))
        if whole.family:
            yield whole


def _name(element: ElementTree.Element) -> str:
    """Without the namespace, which some services forget. Comments have none."""
    return element.tag.rpartition("}")[2] if isinstance(element.tag, str) else ""


def _children(parent: ElementTree.Element | None, name: str) -> list[ElementTree.Element]:
    return [] if parent is None else [child for child in parent if _name(child) == name]


def _child(parent: ElementTree.Element | None, name: str) -> ElementTree.Element | None:
    return next(iter(_children(parent, name)), None)


def _first(parent: ElementTree.Element | None, name: str) -> str:
    return next(filter(None, map(_text, _children(parent, name))), "")


def _text(element: ElementTree.Element) -> str:
    return " ".join("".join(element.itertext()).split())


def _own_text(element: ElementTree.Element | None) -> str:
    """Without the text of other elements inside."""
    return " ".join((element.text or "").split()) if element is not None else ""
