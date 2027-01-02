"""Looks up researchers in ORCID, without a key."""

from collections.abc import Sequence

from bibliograph.plugin_api import (
    AFFILIATION,
    Answer,
    AuthorityRecord,
    AuthoritySource,
    EntityKind,
    NotFound,
    WebService,
    orcid_pid,
    text_fact,
)
from pydantic import Field

ORCID = "https://orcid.org/"
MAX_NOTE = 300
MAX_FACTS = 20
"""At most so many institutions of an entry"""
_JSON = {"Accept": "application/json"}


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


class Orcid(AuthoritySource):
    """Researchers, who register themselves."""

    id = "orcid"
    label = "ORCID"
    kinds = frozenset({EntityKind.PERSON})
    prefix = ORCID
    suggested_place = 10

    def __init__(self, web: WebService):
        self._web = web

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
            note=", ".join(each for each in institutions[:2] if each)[:MAX_NOTE],
            facts=[fact for each in institutions[:MAX_FACTS] for fact in text_fact(AFFILIATION, each)],
        )


def _inverted(family: str, given: str) -> str:
    return ", ".join(part.strip() for part in (family, given) if part.strip())
