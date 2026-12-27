"""The GND, through the interface SRU of the German National Library, whose answers are MARC 21 in XML."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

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
    WebService,
    date_fact,
    geonames_pid,
    gnd_pid,
    node_fact,
    orcid_pid,
    ror_pid,
    wikidata_pid,
)
from sru_marc import Field, Record, Sru, SruError, all_words

from .sources import MAX_FACTS, Source, note_of, words_of

GND = "https://d-nb.info/gnd/"
Related = Sequence[tuple[str | None, str]]
"""Other entries, with identifier and name"""
MAX_RECORDS = 100
"""The service gives no more at once, the newest first"""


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

    def __init__(self, record: Record):
        self._record = record

    def __len__(self) -> int:
        """How much the entry says."""
        return len(self._record)

    def numbers(self, code: str) -> list[str]:
        """Numbers in the GND: `a` is the number of the entry, and `z` has those of entries merged into it."""
        found = (gnd_pid(value) for value in self._record.texts("035", code) if value.startswith("(DE-588)"))
        return [pid for pid in found if pid]

    def is_a(self, kind: _Kind) -> bool:
        """Whether it is an entry for a person, an organization or a place."""
        return kind.letter in self._record.texts("075", "b")

    def name(self, kind: _Kind) -> str:
        """The name. It is empty if the entry was merged into another one."""
        heading = next(self._record.fields(kind.heading), None)
        text = ""
        for code, value in heading.parts if heading else ():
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

    def other_names(self, kind: _Kind) -> list[str]:
        """Other forms of the name."""
        return self._record.texts(kind.others, "a")

    def life(self) -> tuple[str, str]:
        """The dates of birth and death, as `1749-08-28` or `1749`. One that is not certain is empty."""
        born = died = ""
        for field in self._related("548", "datx", "datl"):
            first, _, last = field.get("a").partition("-")
            born, died = born or _date(first), died or _date(last)
        return born, died

    def related(self, tag: str, *relations: str) -> Related:
        """Other entries, in the order of the relations."""
        return [
            (next((gnd_pid(number) for number in field.all("0") if "(DE-588)" in number), None), field.get("a"))
            for field in self._related(tag, *relations)
        ]

    def same(self) -> list[str]:
        """Identifiers in other files."""
        found: list[str | None] = []
        for field in self._record.fields("024"):
            number = field.get("a")
            match field.get("2"):
                case "orcid":
                    found.append(orcid_pid(number))
                case "wikidata":
                    found.append(wikidata_pid(f"http://www.wikidata.org/entity/{number}"))
                case "geonames":
                    found.append(geonames_pid(f"geonames.org/{number}"))
                case "ror":
                    found.append(ror_pid(f"ror.org/{number.rpartition('/')[2]}"))
        return list(dict.fromkeys(pid for pid in found if pid))

    def _related(self, tag: str, *relations: str) -> list[Field]:
        return [field for relation in relations for field in self._record.fields(tag) if relation in field.all("4")]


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

    def __init__(self, web: WebService, is_chosen: Callable[[], bool]):
        super().__init__(web)
        self._sru = Sru(lambda parameters: web.get_bytes("/sru/authorities", parameters), "MARC21-xml")
        self._is_chosen = is_chosen

    def is_ready(self) -> bool:
        return self._is_chosen()

    def pid(self, text: str) -> str | None:
        return gnd_pid(text)

    def search(self, words: Sequence[str], kind: EntityKind, limit: int) -> list[AuthorityRecord]:
        wanted = _KINDS[kind]
        query = f"{all_words(f'{wanted.index}="{{word}}"', ' '.join(words))} and BBG={wanted.group}"
        total, entries = self._ask(query)
        if total > MAX_RECORDS:
            # The known ones are older, and used as subjects
            entries += self._ask(f"{query} and COD=s")[1]

        def rank(entry: _Entry) -> tuple[bool, int]:
            # The service also finds entries by their relatives. People look for the known ones most often
            names = [entry.name(wanted), *entry.other_names(wanted)]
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
        try:
            page = self._sru.search(query, limit=MAX_RECORDS)
        except SruError as error:
            raise ServiceUnavailable(f"{self.label}: {error}") from error
        return page.total, [_Entry(record) for record in page.records]


def _record(entry: _Entry, kind: EntityKind) -> AuthorityRecord | None:
    name = entry.name(_KINDS[kind])
    pids = entry.numbers("a")
    if not pids or not name:
        return None
    is_person = kind is EntityKind.PERSON
    born, died = entry.life() if is_person else ("", "")
    return gnd_record(
        pids[0],
        kind,
        name,
        born=born,
        died=died,
        professions=entry.related("550", "berc", "beru") if is_person else [],
        active_in=entry.related("551", "ortw") if is_person else [],
        seats=[] if is_person else entry.related("551", "orta"),
        same=entry.same(),
    )


def gnd_record(
    pid: str,
    kind: EntityKind,
    name: str,
    *,
    born: str,
    died: str,
    professions: Related,
    active_in: Related,
    seats: Related,
    same: list[str],
) -> AuthorityRecord:
    """The same record for the same entry, whichever service was asked.

    Args:
        pid: The identifier
        kind: What the name stands for
        name: The name
        born: Such as `1749-08-28` or `1749`, or empty
        died: As above
        professions: Of a person
        active_in: Places where a person worked
        seats: Places of an organization
        same: Identifiers in other files
    """
    life = f"{born[:4]}–{died[:4]}" if born and died else f"* {born[:4]}" if born else f"† {died[:4]}" if died else ""
    facts = [*date_fact(BORN, born), *date_fact(DIED, died)]
    for predicate, others in ((OCCUPATION, professions), (WORKPLACE, active_in), (LOCATION, seats)):
        for other, label in others[:MAX_FACTS]:
            facts += node_fact(predicate, other, label)
    note = note_of(life, *(label for _, label in (*professions[:2], *seats[:1])))
    return AuthorityRecord(pid=pid, kind=kind, name=name, note=note, equivalents=same, facts=facts)
