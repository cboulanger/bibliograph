"""The authority files, and how each of them is asked."""

import html
from collections.abc import Callable, Sequence
from urllib.parse import quote

from bibliograph.plugin_api import (
    AFFILIATION,
    BORN,
    COUNTRY,
    DIED,
    LOCATION,
    OCCUPATION,
    REGION,
    WORKPLACE,
    Answer,
    AuthorityRecord,
    AuthoritySource,
    EntityKind,
    InvalidRequest,
    NotFound,
    Statement,
    WebService,
    date_fact,
    geonames_pid,
    gnd_pid,
    issn_pid,
    node_fact,
    orcid_pid,
    ror_pid,
    text_fact,
    wikidata_pid,
)
from pydantic import Field

ORCID = "https://orcid.org/"
ROR = "https://ror.org/"
GND = "https://d-nb.info/gnd/"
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
    return "".join(character if character.isalnum() else " " for character in text).lower().split()


def _note(*parts: str) -> str:
    return ", ".join(part for part in parts if part)[:MAX_NOTE]


def _known_pids(addresses: list[str]) -> list[str]:
    """Those addresses that belong to a file whose identifiers we know, in our form."""
    found = []
    for address in addresses:
        if "orcid.org/" in address:
            found.append(orcid_pid(address))
        elif "d-nb.info/gnd/" in address:
            found.append(gnd_pid(address))
        else:
            found += [recognize(address) for recognize in (geonames_pid, ror_pid, wikidata_pid)]
    return list(dict.fromkeys(pid for pid in found if pid))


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
            note=_note(*institutions[:2]),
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
            pid=pid, kind=kind, name=shown[0], note=_note(place.name, place.country_name), facts=facts
        )


# GND, through lobid


class _Labelled(Answer):
    id: str = ""
    label: str = ""


class _GndEntry(Answer):
    id: str
    type: list[str] = []
    name: str = Field(default="", alias="preferredName")
    born: list[str] = Field(default=[], alias="dateOfBirth")
    died: list[str] = Field(default=[], alias="dateOfDeath")
    professions: list[_Labelled] = Field(default=[], alias="professionOrOccupation")
    places: list[_Labelled] = Field(default=[], alias="placeOfBusiness")
    """Of an organisation"""
    active_in: list[_Labelled] = Field(default=[], alias="placeOfActivity")
    """Of a person"""
    same: list[_Labelled] = Field(default=[], alias="sameAs")


class _GndEntries(Answer):
    member: list[_GndEntry] = []


_GND_TYPES = {
    EntityKind.PERSON: "Person",
    EntityKind.ORGANIZATION: "CorporateBody",
    EntityKind.PUBLISHER: "CorporateBody",
    EntityKind.PLACE: "PlaceOrGeographicName",
}


class Gnd(Source):
    """The authority file of the German-speaking libraries, through the service lobid."""

    id = "gnd"
    label = "GND"
    kinds = frozenset(_GND_TYPES)
    prefix = GND

    def pid(self, text: str) -> str | None:
        return gnd_pid(text)

    def search(self, words: Sequence[str], kind: EntityKind, limit: int) -> list[AuthorityRecord]:
        parameters: dict[str, str | int] = {
            "q": " AND ".join(words),
            "filter": f"type:{_GND_TYPES[kind]}",
            "size": limit,
            "format": "json",
        }
        found = self._web.get(_GndEntries, "/gnd/search", parameters).member
        return [record for each in found if (record := self._record(each, kind))]

    def fetch(self, pid: str) -> AuthorityRecord:
        entry = self._web.get(_GndEntry, f"/gnd/{quote(pid.removeprefix(GND))}.json")
        kind = next((kind for kind, name in _GND_TYPES.items() if name in entry.type), None)
        record = self._record(entry, kind) if kind else None
        if record is None:
            raise NotFound("The entry has no name, or is neither a person, an organisation nor a place")
        # An entry can have moved to another number
        return record.model_copy(
            update={"pid": pid, "equivalents": [each for each in (record.pid, *record.equivalents) if each != pid]}
        )

    @staticmethod
    def _record(entry: _GndEntry, kind: EntityKind) -> AuthorityRecord | None:
        pid = gnd_pid(entry.id)
        if not pid or not entry.name:
            return None
        years = [date[:4] for dates in (entry.born, entry.died) for date in dates[:1]]
        life = "–".join(years) if len(years) == 2 else f"* {years[0]}" if entry.born else ""
        labels = [each.label for each in (*entry.professions[:2], *entry.places[:1])]
        facts = [*date_fact(BORN, "".join(entry.born[:1])), *date_fact(DIED, "".join(entry.died[:1]))]
        for predicate, others in (
            (OCCUPATION, entry.professions),
            (WORKPLACE, entry.active_in),
            (LOCATION, entry.places),
        ):
            for other in others[:MAX_FACTS]:
                facts += node_fact(predicate, gnd_pid(other.id), other.label)
        return AuthorityRecord(
            pid=pid,
            kind=kind,
            name=entry.name,
            note=_note(life, *labels),
            equivalents=_known_pids([each.id for each in entry.same]),
            facts=facts,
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
            note=_note(place.region, place.country),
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
        note = _note(" ".join(pid.removeprefix(ISSN) for pid in pids), html.unescape(journal.publisher))
        return AuthorityRecord(pid=pids[0], kind=EntityKind.JOURNAL, name=title, note=note, equivalents=pids[1:])
