"""The GND, through the interface SRU of the German National Library, whose answers are MARC 21 in XML."""

from collections.abc import Sequence
from dataclasses import dataclass
from unicodedata import normalize

from bibliograph.plugin_api import (
    BORN,
    DIED,
    LOCATION,
    OCCUPATION,
    WORKPLACE,
    AuthorityRecord,
    EntityKind,
    NotFound,
    ServiceUnavailable,
    date_fact,
    geonames_pid,
    gnd_pid,
    node_fact,
    orcid_pid,
    ror_pid,
    wikidata_pid,
)
from lxml import etree

from .sources import MAX_FACTS, Source, note_of, words_of

GND = "https://d-nb.info/gnd/"
MAX_RECORDS = 100
"""The service gives no more at once, the newest first"""
_SRU = "{http://www.loc.gov/zing/srw/}"
_MARC = "{http://www.loc.gov/MARC21/slim}"
_NOT_SORTED = str.maketrans("", "", "\u0098\u009c")
"""Characters around words such as "von" that are left out when sorting"""


@dataclass(frozen=True)
class _Kind:
    index: str
    """Of the search"""
    group: str
    """Of the entries, in the search"""
    letter: str
    """Of the entries, in MARC"""
    heading: str
    """The field with the name"""
    others: str
    """The fields with other forms of the name"""


_PERSON = _Kind("PER", "Tp*", "p", "100", "400")
_ORGANIZATION = _Kind("KOE", "Tb*", "b", "110", "410")
_PLACE = _Kind("GEO", "Tg*", "g", "151", "451")
_KINDS = {
    EntityKind.PERSON: _PERSON,
    EntityKind.ORGANIZATION: _ORGANIZATION,
    EntityKind.PUBLISHER: _ORGANIZATION,
    EntityKind.PLACE: _PLACE,
}


class _Entry:
    """An entry in MARC."""

    def __init__(self, record: etree._Element):
        self._fields: list[tuple[str, list[tuple[str, str]]]] = [
            (
                field.get("tag", ""),
                [(part.get("code", ""), _text(part)) for part in field],
            )
            for field in record.iter(f"{_MARC}datafield")
        ]

    def __len__(self) -> int:
        """How much the entry says."""
        return len(self._fields)

    def values(self, tag: str, code: str) -> list[str]:
        """The parts with a code, of all fields with a tag."""
        return [value for field in self._of(tag) for name, value in field if name == code]

    def numbers(self, code: str) -> list[str]:
        """Numbers in the GND: `a` is the number of the entry, and `z` has those of entries merged into it."""
        found = (gnd_pid(value) for value in self.values("035", code) if value.startswith("(DE-588)"))
        return [pid for pid in found if pid]

    def is_a(self, kind: _Kind) -> bool:
        """Whether it is an entry for a person, an organization or a place."""
        return kind.letter in self.values("075", "b")

    def name(self, kind: _Kind) -> str:
        """The name. It is empty if the entry was merged into another one."""
        text = ""
        for field in self._of(kind.heading)[:1]:
            for code, value in field:
                if not value:
                    continue
                if code == "a":
                    text = value
                elif code == "b" and kind is _PERSON:
                    text += f" {value}"
                elif code in "bx":
                    text += f". {value}"
                elif code == "c":
                    text += f", {value}"
                elif code in "gnz":
                    text += f" ({value})"
        return text

    def life(self) -> tuple[str, str]:
        """The dates of birth and death, as `1749-08-28` or `1749`. One that is not certain is empty."""
        born = died = ""
        for relation in ("datx", "datl"):
            for field in self._of("548"):
                if ("4", relation) in field:
                    first, _, last = next((value for code, value in field if code == "a"), "").partition("-")
                    born, died = born or _date(first), died or _date(last)
        return born, died

    def related(self, tag: str, *relations: str) -> list[tuple[str | None, str]]:
        """Other entries, with identifier and name, in the order of the relations."""
        found = []
        for relation in relations:
            for field in self._of(tag):
                if ("4", relation) in field:
                    pid = next((gnd_pid(value) for code, value in field if code == "0" and "(DE-588)" in value), None)
                    found.append((pid, next((value for code, value in field if code == "a"), "")))
        return found[:MAX_FACTS]

    def same(self) -> list[str]:
        """Identifiers in other files."""
        found: list[str | None] = []
        for field in self._of("024"):
            parts = dict(field)
            number = parts.get("a", "")
            match parts.get("2"):
                case "orcid":
                    found.append(orcid_pid(number))
                case "wikidata":
                    found.append(wikidata_pid(f"http://www.wikidata.org/entity/{number}"))
                case "geonames":
                    found.append(geonames_pid(f"geonames.org/{number}"))
                case "ror":
                    found.append(ror_pid(f"ror.org/{number.rpartition('/')[2]}"))
        return list(dict.fromkeys(pid for pid in found if pid))

    def _of(self, tag: str) -> list[list[tuple[str, str]]]:
        return [parts for name, parts in self._fields if name == tag]


def _text(part: etree._Element) -> str:
    # The service writes "ü" as two characters
    return normalize("NFC", part.text or "").translate(_NOT_SORTED).strip()


def _date(text: str) -> str:
    """`28.08.1749` or `1749` in the form of ISO 8601. Only the year of `XX.XX.1749`, and nothing of `ca. 1749`."""
    parts = text.strip().split(".")
    if not all(part == "XX" or (part.isascii() and part.isdecimal()) for part in parts) or len(parts[-1]) != 4:
        return ""
    if len(parts) == 3 and "XX" not in parts:
        return "-".join(reversed(parts))
    return parts[-1] if len(parts) in (1, 3) else ""


class Gnd(Source):
    """The authority file of the German-speaking libraries."""

    id = "gnd"
    label = "GND"
    kinds = frozenset(_KINDS)
    prefix = GND

    def pid(self, text: str) -> str | None:
        return gnd_pid(text)

    def search(self, words: Sequence[str], kind: EntityKind, limit: int) -> list[AuthorityRecord]:
        wanted = _KINDS[kind]
        # In quotes, words such as "or" are words. They contain only letters and digits
        query = " and ".join([*(f'{wanted.index}="{word}"' for word in words), f"BBG={wanted.group}"])
        total, entries = self._ask(query)
        if total > MAX_RECORDS:
            # The known ones are older, and used as subjects
            entries += self._ask(f"{query} and COD=s")[1]

        def rank(entry: _Entry) -> tuple[bool, int]:
            # The service also finds entries by their relatives. People look for the known ones most often
            names = [entry.name(wanted), *entry.values(wanted.others, "a")]
            return not any(set(words) <= set(words_of(name)) for name in names), -len(entry)

        found: dict[str, AuthorityRecord] = {}
        for entry in sorted((entry for entry in entries if entry.is_a(wanted)), key=rank):
            if record := _record(entry, kind):
                found.setdefault(record.pid, record)
        return list(found.values())[:limit]

    def fetch(self, pid: str) -> AuthorityRecord:
        for entry in self._ask(f'NID="{pid.removeprefix(GND)}"')[1]:
            if pid not in (*entry.numbers("a"), *entry.numbers("z")):
                continue
            kind = next((kind for kind, wanted in _KINDS.items() if entry.is_a(wanted)), None)
            if kind and (record := _record(entry, kind)):
                # An entry can have moved to another number
                others = [each for each in (record.pid, *record.equivalents) if each != pid]
                return record.model_copy(update={"pid": pid, "equivalents": others})
        raise NotFound("There is no person, organization or place with this number")

    def _ask(self, query: str) -> tuple[int, list[_Entry]]:
        """The number of entries that were found, and the first of them."""
        content = self._web.get_bytes(
            "/sru/authorities",
            {
                "version": "1.1",
                "operation": "searchRetrieve",
                "query": query,
                "recordSchema": "MARC21-xml",
                "maximumRecords": MAX_RECORDS,
            },
        )
        try:
            answer = etree.fromstring(content, etree.XMLParser(resolve_entities=False, no_network=True))
            total = int(answer.findtext(f"{_SRU}numberOfRecords") or "")
        except (etree.XMLSyntaxError, ValueError) as error:
            # Without a number, it is a message about a mistake
            raise ServiceUnavailable(f"The answer of {self.label} cannot be read") from error
        return total, [_Entry(record) for record in answer.iter(f"{_MARC}record")]


def _record(entry: _Entry, kind: EntityKind) -> AuthorityRecord | None:
    name = entry.name(_KINDS[kind])
    pids = entry.numbers("a")
    if not pids or not name:
        return None
    is_person = kind is EntityKind.PERSON
    born, died = entry.life() if is_person else ("", "")
    life = f"{born[:4]}–{died[:4]}" if born and died else f"* {born[:4]}" if born else f"† {died[:4]}" if died else ""
    professions = entry.related("550", "berc", "beru") if is_person else []
    active_in = entry.related("551", "ortw") if is_person else []
    seats = [] if is_person else entry.related("551", "orta")
    facts = [*date_fact(BORN, born), *date_fact(DIED, died)]
    for predicate, others in ((OCCUPATION, professions), (WORKPLACE, active_in), (LOCATION, seats)):
        for pid, label in others:
            facts += node_fact(predicate, pid, label)
    return AuthorityRecord(
        pid=pids[0],
        kind=kind,
        name=name,
        note=note_of(life, *(label for _, label in (*professions[:2], *seats[:1]))),
        equivalents=entry.same(),
        facts=facts,
    )
