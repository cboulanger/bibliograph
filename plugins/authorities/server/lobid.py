"""The GND, through the service lobid of the hbz, whose answers are JSON."""

from collections.abc import Callable, Sequence
from urllib.parse import quote

from bibliograph.plugin_api import (
    Answer,
    AuthorityRecord,
    EntityKind,
    NotFound,
    WebService,
    geonames_pid,
    gnd_pid,
    orcid_pid,
    ror_pid,
    wikidata_pid,
)
from pydantic import Field

from .gnd import GND, Related, gnd_record
from .sources import Source


class _Labelled(Answer):
    id: str = ""
    label: str = ""


class _Entry(Answer):
    id: str
    type: list[str] = []
    name: str = Field(default="", alias="preferredName")
    born: list[str] = Field(default=[], alias="dateOfBirth")
    died: list[str] = Field(default=[], alias="dateOfDeath")
    professions: list[_Labelled] = Field(default=[], alias="professionOrOccupation")
    seats: list[_Labelled] = Field(default=[], alias="placeOfBusiness")
    """Of an organisation"""
    active_in: list[_Labelled] = Field(default=[], alias="placeOfActivity")
    """Of a person"""
    same: list[_Labelled] = Field(default=[], alias="sameAs")


class _Entries(Answer):
    member: list[_Entry] = []


_TYPES = {
    EntityKind.PERSON: "Person",
    EntityKind.ORGANIZATION: "CorporateBody",
    EntityKind.PUBLISHER: "CorporateBody",
    EntityKind.PLACE: "PlaceOrGeographicName",
}


class Lobid(Source):
    """The same entries as those of `Gnd`. An administrator chooses one of the two."""

    id = "gnd"
    label = "GND"
    kinds = frozenset(_TYPES)
    prefix = GND

    def __init__(self, web: WebService, is_chosen: Callable[[], bool]):
        super().__init__(web)
        self._is_chosen = is_chosen

    def is_ready(self) -> bool:
        return self._is_chosen()

    def pid(self, text: str) -> str | None:
        return gnd_pid(text)

    def search(self, words: Sequence[str], kind: EntityKind, limit: int) -> list[AuthorityRecord]:
        parameters: dict[str, str | int] = {
            "q": " AND ".join(words),
            "filter": f"type:{_TYPES[kind]}",
            "size": limit,
            "format": "json",
        }
        found = self._web.get(_Entries, "/gnd/search", parameters).member
        return [record for each in found if (record := _record(each, kind))]

    def fetch(self, pid: str) -> AuthorityRecord:
        entry = self._web.get(_Entry, f"/gnd/{quote(pid.removeprefix(GND))}.json")
        kind = next((kind for kind, name in _TYPES.items() if name in entry.type), None)
        record = _record(entry, kind) if kind else None
        if record is None:
            raise NotFound("The entry has no name, or is neither a person, an organisation nor a place")
        # An entry can have moved to another number
        others = [each for each in (record.pid, *record.equivalents) if each != pid]
        return record.model_copy(update={"pid": pid, "equivalents": others})


def _record(entry: _Entry, kind: EntityKind) -> AuthorityRecord | None:
    pid = gnd_pid(entry.id)
    if not pid or not entry.name:
        return None
    return gnd_record(
        pid,
        kind,
        entry.name,
        born="".join(entry.born[:1]),
        died="".join(entry.died[:1]),
        professions=_related(entry.professions),
        active_in=_related(entry.active_in),
        seats=_related(entry.seats),
        same=_known_pids([each.id for each in entry.same]),
    )


def _related(others: list[_Labelled]) -> Related:
    return [(gnd_pid(other.id), other.label) for other in others]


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
