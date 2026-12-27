"""The authority files, and how each of them is asked."""

import html
from collections.abc import Callable, Sequence
from unicodedata import normalize

from bibliograph.plugin_api import (
    AFFILIATION,
    COUNTRY,
    LOCATION,
    REGION,
    Answer,
    AuthorityRecord,
    AuthoritySource,
    EntityKind,
    InvalidRequest,
    NotFound,
    Statement,
    WebService,
    geonames_pid,
    issn_pid,
    node_fact,
    orcid_pid,
    ror_pid,
    text_fact,
)
from pydantic import Field

ORCID = "https://orcid.org/"
ROR = "https://ror.org/"
GEONAMES = "https://sws.geonames.org/"
ISSN = "urn:issn:"
MAX_NOTE = 300
MAX_FACTS = 20
"""At most so many institutions, professions or places of an entry"""
_JSON = {"Accept": "application/json"}


class Source(AuthoritySource):
    """An authority file on the web."""

    def __init__(self, web: WebService):
        self._web = web


def words_of(text: str) -> list[str]:
    """Only words in lower case. The services give other characters a meaning, and words such as `OR`."""
    letters = normalize("NFC", text)
    return "".join(character if character.isalnum() else " " for character in letters).lower().split()


def note_of(*parts: str) -> str:
    """What helps to recognize an entry, in one line. Empty parts are left out."""
    return ", ".join(part for part in parts if part)[:MAX_NOTE]


# ORCID


class _Value(Answer):
    value: str = ""


class _FoundPerson(Answer):
    orcid: str = Field(alias="orcid-id")
    given: str = Field(default="", alias="given-names")
    family: str = Field(default="", alias="family-names")
    credit: str = Field(default="", alias="credit-name")
    institutions: list[str] = Field(default=[], alias="institution-name")


class _FoundPersons(Answer):
    result: list[_FoundPerson] = Field(default=[], alias="expanded-result")


class _PersonName(Answer):
    given: _Value = Field(default=_Value(), alias="given-names")
    family: _Value = Field(default=_Value(), alias="family-name")
    credit: _Value = Field(default=_Value(), alias="credit-name")


class _Person(Answer):
    name: _PersonName | None = None


class Orcid(Source):
    """Researchers, who register themselves."""

    id = "orcid"
    label = "ORCID"
    kinds = frozenset({EntityKind.PERSON})
    prefix = ORCID

    def pid(self, text: str) -> str | None:
        return orcid_pid(text)

    def search(self, words: Sequence[str], kind: EntityKind, limit: int) -> list[AuthorityRecord]:
        return self._search(" AND ".join(f"given-and-family-names:{word}" for word in words), limit)

    def _search(self, query: str, limit: int) -> list[AuthorityRecord]:
        found = self._web.get(_FoundPersons, "/expanded-search/", {"q": query, "rows": limit}, _JSON).result
        records = []
        for person in found:
            pid = orcid_pid(person.orcid)
            name = _inverted(person.family, person.given) or person.credit
            if pid and name:
                records.append(self._record(pid, name, person.institutions))
        return records

    def fetch(self, pid: str) -> AuthorityRecord:
        # Only the search has the institutions, but it does not know new entries yet
        found = self._search(f"orcid:{pid.removeprefix(ORCID)}", 1)
        if found and found[0].pid == pid:
            return found[0]
        name = self._web.get(_Person, f"/{pid.removeprefix(ORCID)}/person", headers=_JSON).name
        text = _inverted(name.family.value, name.given.value) or name.credit.value if name else ""
        if not text:
            raise NotFound("The person does not show a name")
        return self._record(pid, text, [])

    @staticmethod
    def _record(pid: str, name: str, institutions: list[str]) -> AuthorityRecord:
        return AuthorityRecord(
            pid=pid,
            kind=EntityKind.PERSON,
            name=name,
            note=note_of(*institutions[:2]),
            facts=[fact for each in institutions[:MAX_FACTS] for fact in text_fact(AFFILIATION, each)],
        )


def _inverted(family: str, given: str) -> str:
    return ", ".join(part.strip() for part in (family, given) if part.strip())


# ROR


class _RorName(Answer):
    value: str
    types: list[str] = []


class _GeoNamesDetails(Answer):
    name: str = ""
    country_name: str = ""


class _Location(Answer):
    geonames_id: int = 0
    geonames_details: _GeoNamesDetails = _GeoNamesDetails()


class _Organization(Answer):
    id: str
    names: list[_RorName] = []
    locations: list[_Location] = []


class _Organizations(Answer):
    items: list[_Organization] = []


class Ror(Source):
    """Research organisations."""

    id = "ror"
    label = "ROR"
    kinds = frozenset({EntityKind.ORGANIZATION, EntityKind.PUBLISHER})
    prefix = ROR

    def pid(self, text: str) -> str | None:
        return ror_pid(text)

    def search(self, words: Sequence[str], kind: EntityKind, limit: int) -> list[AuthorityRecord]:
        found = self._web.get(_Organizations, "/organizations", {"query": " ".join(words)}).items
        return [record for each in found[:limit] if (record := self._record(each, kind))]

    def fetch(self, pid: str) -> AuthorityRecord:
        record = self._record(
            self._web.get(_Organization, f"/organizations/{pid.removeprefix(ROR)}"), EntityKind.ORGANIZATION
        )
        if record is None:
            raise NotFound("The entry has no name")
        return record

    @staticmethod
    def _record(found: _Organization, kind: EntityKind) -> AuthorityRecord | None:
        pid = ror_pid(found.id)
        shown = [name.value for name in found.names if "ror_display" in name.types] or [
            name.value for name in found.names
        ]
        if not pid or not shown:
            return None
        place = found.locations[0].geonames_details if found.locations else _GeoNamesDetails()
        facts: list[Statement] = []
        for location in found.locations[:MAX_FACTS]:
            if there := geonames_pid(f"geonames.org/{location.geonames_id}") if location.geonames_id else None:
                facts += node_fact(LOCATION, there, location.geonames_details.name)
                facts += text_fact(COUNTRY, location.geonames_details.country_name, there)
        return AuthorityRecord(
            pid=pid, kind=kind, name=shown[0], note=note_of(place.name, place.country_name), facts=facts
        )


# GeoNames


class _Place(Answer):
    id: str = Field(default="", alias="geonameId")
    name: str = ""
    region: str = Field(default="", alias="adminName1")
    country: str = Field(default="", alias="countryName")


class _Places(Answer):
    geonames: list[_Place] = []


class GeoNames(Source):
    """Places. It needs the name of a user, which the administrator enters as a key."""

    id = "geonames"
    label = "GeoNames"
    kinds = frozenset({EntityKind.PLACE})
    prefix = GEONAMES

    def __init__(self, web: WebService, username: Callable[[], str | None]):
        super().__init__(web)
        self._username = username

    def is_ready(self) -> bool:
        return bool(self._username())

    def pid(self, text: str) -> str | None:
        return geonames_pid(text)

    def search(self, words: Sequence[str], kind: EntityKind, limit: int) -> list[AuthorityRecord]:
        found = self._web.get(_Places, "/searchJSON", {"q": " ".join(words), "maxRows": limit, **self._user()}).geonames
        return [record for each in found if (record := self._record(each))]

    def fetch(self, pid: str) -> AuthorityRecord:
        number = pid.removeprefix(GEONAMES).rstrip("/")
        record = self._record(self._web.get(_Place, "/getJSON", {"geonameId": number, **self._user()}))
        if record is None:
            raise NotFound("The entry has no name")
        return record

    def _user(self) -> dict[str, str]:
        username = self._username()
        if not username:
            raise InvalidRequest("An administrator has to enter the user name for GeoNames first")
        return {"username": username}

    @staticmethod
    def _record(place: _Place) -> AuthorityRecord | None:
        pid = geonames_pid(f"geonames.org/{place.id}")
        if not pid or not place.name:
            return None
        return AuthorityRecord(
            pid=pid,
            kind=EntityKind.PLACE,
            name=place.name,
            note=note_of(place.region, place.country),
            facts=[*text_fact(REGION, place.region), *text_fact(COUNTRY, place.country)],
        )


# Journals, through Crossref


class _Journal(Answer):
    title: str = ""
    publisher: str = ""
    ISSN: list[str] = []


class _Journals(Answer):
    items: list[_Journal] = []


class _JournalsAnswer(Answer):
    message: _Journals


class _JournalAnswer(Answer):
    message: _Journal


class Journals(Source):
    """Journals with their ISSN, as Crossref knows them."""

    id = "journals"
    label = "ISSN"
    kinds = frozenset({EntityKind.JOURNAL})
    prefix = ISSN

    def pid(self, text: str) -> str | None:
        return issn_pid(text)

    def search(self, words: Sequence[str], kind: EntityKind, limit: int) -> list[AuthorityRecord]:
        parameters: dict[str, str | int] = {"query": " ".join(words), "rows": limit}
        found = self._web.get(_JournalsAnswer, "/journals", parameters).message.items
        return [record for each in found if (record := self._record(each))]

    def fetch(self, pid: str) -> AuthorityRecord:
        record = self._record(self._web.get(_JournalAnswer, f"/journals/{pid.removeprefix(ISSN)}").message)
        if record is None:
            raise NotFound("The entry has no name")
        return record.model_copy(update={"pid": pid, "equivalents": [*record.equivalents, record.pid]})

    @staticmethod
    def _record(journal: _Journal) -> AuthorityRecord | None:
        # Crossref repeats some numbers, and has HTML in some titles
        pids = list(dict.fromkeys(pid for number in journal.ISSN if (pid := issn_pid(number))))
        title = html.unescape(journal.title)
        if not pids or not title:
            return None
        note = note_of(" ".join(pid.removeprefix(ISSN) for pid in pids), html.unescape(journal.publisher))
        return AuthorityRecord(pid=pids[0], kind=EntityKind.JOURNAL, name=title, note=note, equivalents=pids[1:])
