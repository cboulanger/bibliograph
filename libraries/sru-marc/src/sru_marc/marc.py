"""Records in MARC 21, see https://www.loc.gov/marc/, and in UNIMARC, which has other numbers for the same things."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from unicodedata import normalize
from xml.etree import ElementTree

# These enclose words that are ignored when names and titles are sorted. Libraries in Austria and Switzerland write << and >>
_NO_SORT = str.maketrans("", "", "\x88\x89\x98\x9c¬")


@dataclass
class Field:
    """A field with its parts."""

    tag: str
    first: str = " "
    """First indicator"""
    second: str = " "
    parts: list[tuple[str, str]] = field(default_factory=list)

    def all(self, code: str) -> list[str]:
        """All parts with a code."""
        return [text for name, text in self.parts if name == code]

    def get(self, code: str) -> str:
        """The first part with a code, or nothing."""
        return next(iter(self.all(code)), "")


class Record:
    """A record, read from MARCXML or MarcXchange."""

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

    def __len__(self) -> int:
        """The number of fields, without control fields."""
        return len(self._fields)

    @property
    def id(self) -> str:
        """Number in the catalogue."""
        return self._control.get("001", "").strip()

    @property
    def is_unimarc(self) -> bool:
        """Whether the title is where UNIMARC has it. MARC 21 has no field 200."""
        tags = {each.tag for each in self._fields}
        return "200" in tags and "245" not in tags

    def control(self, tag: str) -> str:
        """A field without parts."""
        return self._control.get(tag, "")

    def fields(self, *tags: str) -> Iterator[Field]:
        """All fields with these tags, in their order."""
        return (each for each in self._fields if each.tag in tags)

    def text(self, tag: str, code: str) -> str:
        """The first part with a code in fields with a tag, or nothing."""
        return next(iter(self.texts(tag, code)), "")

    def texts(self, tag: str, code: str) -> list[str]:
        """All parts with a code in fields with a tag."""
        return [text for each in self.fields(tag) for text in each.all(code)]


def _clean(text: str) -> str:
    # Some libraries write "ü" as two characters
    return " ".join(normalize("NFC", text.translate(_NO_SORT).replace("<<", "").replace(">>", "")).split())
