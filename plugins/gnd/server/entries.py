"""What the two services for the GND have in common."""

from collections.abc import Sequence

from bibliograph.plugin_api import (
    BORN,
    DIED,
    LOCATION,
    OCCUPATION,
    WORKPLACE,
    AuthorityRecord,
    AuthoritySource,
    EntityKind,
    WebService,
    date_fact,
    gnd_pid,
    node_fact,
)

GND = "https://d-nb.info/gnd/"
Related = Sequence[tuple[str | None, str]]
"""Other entries, with identifier and name"""
MAX_NOTE = 300
MAX_FACTS = 20
"""At most so many professions or places of an entry"""


class Gnd(AuthoritySource):
    """The authority file of the German-speaking libraries. Each service is a subclass."""

    id = "gnd"
    label = "GND"
    kinds = frozenset({EntityKind.PERSON, EntityKind.ORGANIZATION, EntityKind.PUBLISHER, EntityKind.PLACE})
    prefix = GND
    suggested_place = 20

    def __init__(self, web: WebService):
        self._web = web

    def pid(self, text: str) -> str | None:
        return gnd_pid(text)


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
    parts = (life, *(label for _, label in (*professions[:2], *seats[:1])))
    note = ", ".join(part for part in parts if part)[:MAX_NOTE]
    return AuthorityRecord(pid=pid, kind=kind, name=name, note=note, equivalents=same, facts=facts)
