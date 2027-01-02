"""Who has created and changed items: the setting, and what the editor shows."""

from collections.abc import Iterable, Mapping
from enum import StrEnum

from bibliograph.plugin_api import Contribution, KnownPerson, SettingField, SettingOption
from pydantic import BaseModel

PEOPLE = "people"
"""ID of the setting"""


class People(StrEnum):
    """What happens with the information who creates and changes items."""

    RECORD = "record"
    KEEP = "keep"
    """Record nothing more"""
    DELETE = "delete"
    """In addition, delete what was recorded"""


PEOPLE_FIELD = SettingField(
    id=PEOPLE,
    kind="choice",
    default=People.RECORD,
    labels={"en": "Who has created and changed items", "de": "Wer Einträge angelegt und geändert hat"},
    options=[
        SettingOption(value=People.RECORD, labels={"en": "Record it", "de": "Aufzeichnen"}),
        SettingOption(value=People.KEEP, labels={"en": "Do not record it any more", "de": "Nicht mehr aufzeichnen"}),
        SettingOption(
            value=People.DELETE,
            labels={
                "en": "Do not record it any more, and delete what was recorded",
                "de": "Nicht mehr aufzeichnen und Aufgezeichnetes löschen",
            },
        ),
    ],
    help={
        "en": "Members of a library see it in the editor, and managers can query it in the knowledge graph. It is never exported. Deleting cannot be undone. Snapshots from before still contain the names.",
        "de": "Mitglieder einer Bibliothek sehen es im Editor, und wer sie verwaltet, kann es im Wissensgraphen abfragen. Es wird nie exportiert. Das Löschen lässt sich nicht rückgängig machen. Ältere Sicherungspunkte enthalten die Angaben weiterhin.",
    },
)


class Contributor(BaseModel):
    """Somebody who has created or changed an item."""

    name: str
    """Empty if it is not known, for example because the user was deleted"""
    created: str | None = None
    """When this person has created the item, in UTC. Empty if the time is not known. Null: somebody else has created it"""
    modified: str | None = None
    """When this person has changed the item the last time, in the same way"""


def contributors(found: Iterable[Contribution], people: Mapping[str, KnownPerson]) -> list[Contributor]:
    """Put together what the same person has done.

    Args:
        found: As the library returns it, with the latest first
        people: Those who are in it
    """
    result: dict[str, Contributor] = {}
    for each in found:
        known = people[each.person]
        # A user can also be known by an account in another system
        entry = result.setdefault(known.user or known.address or each.person, Contributor(name=known.name))
        if each.action == "created":
            entry.created = each.time
        elif entry.modified is None or each.time > entry.modified:
            entry.modified = each.time
    return list(result.values())
