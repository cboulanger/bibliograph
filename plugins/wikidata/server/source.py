"""Asks Wikidata, see https://www.wikidata.org/w/api.php and https://www.mediawiki.org/wiki/Help:Extension:WikibaseCirrusSearch."""

from collections.abc import Callable, Iterable, Sequence
from itertools import takewhile

from bibliograph.plugin_api import (
    BORN,
    DIED,
    Answer,
    AuthorityRecord,
    AuthoritySource,
    EntityKind,
    NotFound,
    ServiceUnavailable,
    WebService,
    date_fact,
    geonames_pid,
    gnd_pid,
    issn_pid,
    orcid_pid,
    ror_pid,
    wikidata_pid,
)
from pydantic import Field

PREFIX = "http://www.wikidata.org/entity/"
LANGUAGES = {
    "en": ("English", "Englisch"),
    "de": ("German", "Deutsch"),
    "fr": ("French", "Französisch"),
    "es": ("Spanish", "Spanisch"),
    "it": ("Italian", "Italienisch"),
    "nl": ("Dutch", "Niederländisch"),
    "pt": ("Portuguese", "Portugiesisch"),
}
"""Languages that can be chosen, with their names in English and German"""
ALL_LANGUAGES = "mul"
"""Wikidata's code for a name that is the same in all languages"""
MAX_NOTE = 300
MAX_ITEMS = 50
"""Wikidata describes at most so many items at once"""
YEAR = 9
"""Precision of a date of which at least the year is known. The month has 10 and the day 11"""
GREGORIAN = "http://www.wikidata.org/entity/Q1985727"

# Properties
INSTANCE_OF = "P31"
FAMILY_NAMES = ("P734", "P1950")
"""The second one is the second family name of Spanish names"""
BIRTH = "P569"
DEATH = "P570"
ISSN = "P236"
ROR = "P6782"
GEONAMES = "P1566"
COORDINATES = "P625"
POPULATION = "P1082"
PUBLISHER_NUMBER = "P3035"
"""The part of an ISBN that stands for the publisher"""
ORGANIZATION = (ROR, "P1454", "P159", "P2427", "P749", "P1128")
"""ROR, legal form, headquarters, GRID, parent organisation, number of employees: only organisations have these.

Wikidata's search cannot ask for all classes below `organization`, of which there are thousands."""

HUMAN = "Q5"
PUBLISHERS = ("Q2085381", "Q1320047", "Q479716")
"""Publisher, book publisher, university press"""
SPDX = "P2479"
"""The short name of a license, such as `CC-BY-4.0`"""
LICENSES = (
    "Q79719",
    "Q207621",
    "Q284742",
    "Q196294",
    "Q30939938",
    "Q3943414",
    "Q25047642",
    "Q50424085",
)
"""License, software license, Creative Commons license, free license, open license, free software license,
public-domain-equivalent license, and copyright status, such as `public domain`"""
LANGUAGE_CODES = ("P218", "P219", "P220")
"""ISO 639-1, 639-2 and 639-3"""
LANGUAGE = "Q34770"
ISIL = "P791"
"""The identifier of a library. Catalogues are often named after their library"""
CATALOGS = ("Q526334", "Q1982918", "Q1789476", "Q7094076", "Q212805", "Q5281480", "Q45787211")
"""Union catalog, online public access catalog, bibliographic database, online database, digital library,
disciplinary repository, preprint server"""
CATALOG_NOISE = frozenset({"doi", "org", "isbn"})
"""Zotero writes `DOI.org (Crossref)`, `arXiv.org` and `K10plus ISBN`"""

_IDENTIFIERS: dict[str, Callable[[str], str | None]] = {
    "P496": orcid_pid,
    "P227": gnd_pid,
    ROR: lambda number: ror_pid(f"https://ror.org/{number}"),
    GEONAMES: lambda number: geonames_pid(f"https://sws.geonames.org/{number}/"),
    ISSN: issn_pid,
}
"""Properties with identifiers of other files"""


def _has(*conditions: str) -> str:
    """The condition that an item has one of these properties, or one of these values of a property."""
    return "haswbstatement:" + "|".join(conditions)


_CONDITIONS = {
    EntityKind.PERSON: _has(f"{INSTANCE_OF}={HUMAN}"),
    EntityKind.ORGANIZATION: f"{_has(*ORGANIZATION)} -{_has(f'{INSTANCE_OF}={HUMAN}')}",
    EntityKind.PUBLISHER: _has(*(f"{INSTANCE_OF}={each}" for each in PUBLISHERS), PUBLISHER_NUMBER),
    # Universities have coordinates too
    EntityKind.PLACE: f"{_has(GEONAMES, COORDINATES)} -{_has(ROR)}",
    EntityKind.JOURNAL: _has(ISSN),
    EntityKind.LICENSE: _has(SPDX, *(f"{INSTANCE_OF}={each}" for each in LICENSES)),
    EntityKind.LANGUAGE: _has(*LANGUAGE_CODES, f"{INSTANCE_OF}={LANGUAGE}"),
    EntityKind.CATALOG: _has(ISIL, *(f"{INSTANCE_OF}={each}" for each in CATALOGS)),
}


class _Error(Answer):
    code: str = ""


class _Page(Answer):
    title: str


class _Pages(Answer):
    search: list[_Page] = []


class _Found(Answer):
    error: _Error | None = None
    query: _Pages = _Pages()


class _Text(Answer):
    value: str = ""


class _Value(Answer):
    """A value of a property. Which of these there are depends on its type."""

    id: str = ""
    time: str = ""
    calendar: str = Field(default="", alias="calendarmodel")
    precision: float = 0
    """Dates have whole numbers, coordinates have others"""


class _Data(Answer):
    value: str | _Value = ""


class _Snak(Answer):
    data: _Data = Field(default=_Data(), alias="datavalue")


class _Statement(Answer):
    snak: _Snak = Field(default=_Snak(), alias="mainsnak")
    rank: str = "normal"


class _Item(Answer):
    id: str = ""
    labels: dict[str, _Text] = {}
    descriptions: dict[str, _Text] = {}
    claims: dict[str, list[_Statement]] = {}

    def values(self, *properties: str) -> list[str | _Value]:
        """The values of these properties, those that Wikidata prefers first. Refuted ones are left out."""
        statements = [each for name in properties for each in self.claims.get(name, []) if each.rank != "deprecated"]
        statements.sort(key=lambda statement: statement.rank != "preferred")
        return [statement.snak.data.value for statement in statements]

    def ids(self, *properties: str) -> list[str]:
        """The items that are values of these properties."""
        return [value.id for value in self.values(*properties) if isinstance(value, _Value) and value.id]

    def year(self, name: str) -> str:
        """The year of a date, or an empty text if it is unknown or before the common era."""
        for value in self.values(name):
            if isinstance(value, _Value) and value.precision >= YEAR and value.time.startswith("+"):
                return value.time[1:].partition("-")[0].lstrip("0")
        return ""

    def date(self, name: str) -> str:
        """A date as exactly as it is known, such as `1749-08-28` or `1749`, or an empty text, as in `year`.

        Dates in the Julian calendar are cut to the year, because the day is another one in the calendar of today.
        """
        for value in self.values(name):
            if isinstance(value, _Value) and value.precision >= YEAR and value.time.startswith("+"):
                parts = value.time[1:].partition("T")[0].split("-")
                return "-".join(parts[: int(value.precision) - YEAR + 1] if value.calendar == GREGORIAN else parts[:1])
        return ""


class _Items(Answer):
    error: _Error | None = None
    entities: dict[str, _Item] = {}


class Wikidata(AuthoritySource):
    """The items of Wikidata."""

    id = "wikidata"
    label = "Wikidata"
    kinds = frozenset(_CONDITIONS)
    prefix = PREFIX

    def __init__(self, web: WebService, language: Callable[[], str]):
        """
        Args:
            web: The API
            language: Returns the code of the language in which names are wanted
        """
        self._web = web
        self._language = language

    def pid(self, text: str) -> str | None:
        """Recognizes the number of an item, and the addresses of its page."""
        return wikidata_pid(text)

    def search(self, words: Sequence[str], kind: EntityKind, limit: int) -> list[AuthorityRecord]:
        """Search in the names of all languages, also in the other names of an item."""
        if kind is EntityKind.PERSON:
            # All words have to occur, but Wikidata seldom has initials
            words = [word for word in words if len(word) > 1 or not word.isascii()] or words
        elif kind is EntityKind.LICENSE:
            words = _license_words(words)
        elif kind is EntityKind.CATALOG:
            words = [word for word in words if word not in CATALOG_NOISE] or words
        # Without `inlabel`, names in English come first, and `München` finds everything in the city before the city
        by_name = [_CONDITIONS[kind], *(f"inlabel:{word}" for word in words)]
        codes = _language_codes(words) if kind is EntityKind.LANGUAGE else []
        by_code = [_has(*(f"{name}={code}" for code in codes for name in LANGUAGE_CODES))] if codes else []
        # Some short names look like codes, such as `Vai`
        numbers = (self._find(by_code, limit) if by_code else []) or self._find(by_name, limit)
        items = self._items(numbers)
        described = [(PREFIX + number, items[number]) for number in numbers if number in items]
        return self._records(described, lambda _: kind)

    def _find(self, conditions: Sequence[str], limit: int) -> list[str]:
        """The numbers of the items that fulfil all conditions, best first."""
        parameters: dict[str, str | int] = {
            "action": "query",
            "list": "search",
            "srsearch": " ".join(conditions),
            "srlimit": min(limit, MAX_ITEMS),
            "srprop": "",
            "srinfo": "",
            "format": "json",
        }
        found = self._web.get(_Found, "", parameters)
        _check(found.error)
        return [page.title for page in found.query.search]

    def fetch(self, pid: str) -> AuthorityRecord:
        """One item. If it was merged with another one, that one is described."""
        items = self._items([pid.removeprefix(PREFIX)])
        records = self._records([(pid, item) for item in items.values()], _kind)
        if not records:
            raise NotFound("Wikidata has no such item, or it has no name")
        return records[0]

    def _records(
        self, items: Sequence[tuple[str, _Item]], kind_of: Callable[[_Item], EntityKind]
    ) -> list[AuthorityRecord]:
        """Describe items. Those without a name are left out."""
        kinds = [kind_of(item) for _, item in items]
        persons = [item for (_, item), kind in zip(items, kinds, strict=True) if kind is EntityKind.PERSON]
        numbers = dict.fromkeys(number for person in persons for number in person.ids(*FAMILY_NAMES))
        family_names = self._items(list(numbers)[:MAX_ITEMS], "labels")
        records = []
        for (pid, item), kind in zip(items, kinds, strict=True):
            name = self._text(item.labels)
            if not name:
                continue
            if kind is EntityKind.PERSON:
                found = [family_names[number] for number in item.ids(*FAMILY_NAMES) if number in family_names]
                name = _inverted(name, [text.value for family in found for text in family.labels.values()])
            same = [wikidata_pid(item.id), *_identifiers(item)]
            records.append(
                AuthorityRecord(
                    pid=pid,
                    kind=kind,
                    name=name,
                    note=_note(item, kind, self._text(item.descriptions)),
                    equivalents=list(dict.fromkeys(other for other in same if other and other != pid)),
                    facts=[*date_fact(BORN, item.date(BIRTH)), *date_fact(DIED, item.date(DEATH))]
                    if kind is EntityKind.PERSON
                    else [],
                )
            )
        return records

    def _items(self, numbers: Sequence[str], parts: str = "labels|descriptions|claims") -> dict[str, _Item]:
        """Items by number. If one was merged with another one, its key can be either number."""
        if not numbers:
            return {}
        parameters = {
            "action": "wbgetentities",
            "ids": "|".join(numbers),
            "props": parts,
            "languages": "|".join(self._languages()),
            "format": "json",
        }
        answer = self._web.get(_Items, "", parameters)
        _check(answer.error)
        return answer.entities

    def _languages(self) -> list[str]:
        """The codes of all languages in which names are useful, best first."""
        return list(dict.fromkeys([self._language(), ALL_LANGUAGES, *LANGUAGES]))

    def _text(self, texts: dict[str, _Text]) -> str:
        return next((texts[each].value for each in self._languages() if each in texts), "")


def _check(error: _Error | None) -> None:
    """Wikidata reports errors with the status 200."""
    if error is None:
        return
    if error.code == "no-such-entity":
        raise NotFound("Wikidata has no such item")
    raise ServiceUnavailable(f"Wikidata has answered with the error {error.code}")


def _kind(item: _Item) -> EntityKind:
    """What an item stands for, as far as its properties tell."""
    classes = item.ids(INSTANCE_OF)
    if HUMAN in classes:
        return EntityKind.PERSON
    if SPDX in item.claims or any(each in classes for each in LICENSES):
        return EntityKind.LICENSE
    if LANGUAGE in classes or any(each in item.claims for each in LANGUAGE_CODES):
        return EntityKind.LANGUAGE
    if ISSN in item.claims:
        return EntityKind.JOURNAL
    if PUBLISHER_NUMBER in item.claims or any(each in classes for each in PUBLISHERS):
        return EntityKind.PUBLISHER
    if any(each in classes for each in CATALOGS):
        return EntityKind.CATALOG
    # Some cities have a legal form
    if POPULATION in item.claims:
        return EntityKind.PLACE
    if not any(each in item.claims for each in ORGANIZATION) and (
        GEONAMES in item.claims or COORDINATES in item.claims
    ):
        return EntityKind.PLACE
    return EntityKind.ORGANIZATION


def _license_words(words: Sequence[str]) -> Sequence[str]:
    """Those of the usual short name, such as `CC BY 4.0`, if a license is given by its address at Creative Commons.

    Many records have only the address, such as `https://creativecommons.org/licenses/by/4.0/legalcode`.
    """
    if "creativecommons" not in words:
        return words
    path = takewhile(lambda word: word not in ("deed", "legalcode"), words[words.index("creativecommons") + 1 :])
    name = [word for word in path if word not in ("org", "licenses", "publicdomain")]
    return ["cc", *name] if name else words


def _language_codes(words: Sequence[str]) -> list[str]:
    """The codes of ISO 639 if the words are such, as in `de`, `ger eng` or `de-CH`, whose second part is a country."""
    if not all(len(word) in (2, 3) and word.isascii() and word.isalpha() for word in words):
        return []
    return list(words[:1] if len(words[0]) == 2 else words)


def _identifiers(item: _Item) -> list[str]:
    """Those in other files, in the one way in which Bibliograph writes them."""
    return [
        pid
        for name, recognize in _IDENTIFIERS.items()
        for value in item.values(name)
        if isinstance(value, str) and (pid := recognize(value))
    ]


def _inverted(name: str, family_names: Iterable[str]) -> str:
    """The name with the family name first, such as `Goethe, Johann Wolfgang von`.

    Args:
        name: As Wikidata writes it
        family_names: All that Wikidata knows. Only those at the end of the name count: names such as `Mao Zedong` stay
    """
    given = name.split()
    # The shortest one first: `Goethe` and not `von Goethe`
    unused = sorted({tuple(each.casefold().split()) for each in family_names if each.strip()}, key=len)
    family: list[str] = []
    while True:
        words = [word.casefold() for word in given]
        last = next((each for each in unused if len(each) < len(words) and tuple(words[-len(each) :]) == each), None)
        if last is None:
            return f"{' '.join(family)}, {' '.join(given)}" if family else name
        # Two family names, as in `Gabriel García Márquez`
        family = given[-len(last) :] + family
        given = given[: -len(last)]
        unused.remove(last)


def _note(item: _Item, kind: EntityKind, description: str) -> str:
    """What distinguishes the item from others with the same name."""
    first = ""
    if kind is EntityKind.JOURNAL:
        first = " ".join(value for value in item.values(ISSN) if isinstance(value, str))
    elif kind is EntityKind.LICENSE:
        first = next((value for value in item.values(SPDX) if isinstance(value, str)), "")
    elif kind is EntityKind.LANGUAGE:
        first = " ".join(dict.fromkeys(value for value in item.values(*LANGUAGE_CODES) if isinstance(value, str)))
    elif kind is EntityKind.PERSON:
        born, died = item.year(BIRTH), item.year(DEATH)
        # Most descriptions of persons contain the years
        if born and died and born not in description:
            first = f"{born}–{died}"
        elif born and born not in description:
            first = f"* {born}"
    return ", ".join(part for part in (first, description) if part)[:MAX_NOTE]
