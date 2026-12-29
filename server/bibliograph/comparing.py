"""Compares items that describe the same publication, and puts the chosen values together for one of them.

Libraries can have other types and fields. Here, a field is known by its general name, for example `publicationTitle` for the
`bookTitle` of a chapter.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import NamedTuple

from pydantic import BaseModel

from bibliograph.adapting import new_pids
from bibliograph.library_api import Creator, Item, ItemChange, Schema
from bibliograph.user_libraries import Place

OF_THE_COPY = frozenset({"extra", "libraryCatalog", "accessDate", "archive", "archiveLocation", "callNumber", "rights"})
"""What describes a copy or a catalogue, and not the publication. It stays in its library"""

TYPE_PART = "type"
CREATORS_PART = "creators"


class Candidate(NamedTuple):
    """One of the items to merge."""

    place: Place
    item: Item
    schema: Schema

    @property
    def library(self) -> str:
        """The library in which it is."""
        return self.place.library

    def fields(self) -> dict[str, str]:
        """The names of the fields that have a value, by their general names."""
        return {_general(name, self.item.type, self.schema): name for name in self.item.fields}


def _general(name: str, item_type: str, schema: Schema) -> str:
    info = schema.fields.get(name)
    base = (info.base if info else None) or name
    # A type could have two fields for the same
    return base if schema.field_for(item_type, base) == name else name


@dataclass(frozen=True)
class ComparedPart:
    """Something in which the items can differ."""

    name: str
    """`TYPE_PART`, `CREATORS_PART`, or the general name of a field"""
    library: str = ""
    """Only for what describes a copy: the library to which it belongs"""

    @property
    def id(self) -> str:
        """Identifies the part in requests."""
        return f"{self.library}:{self.name}" if self.library else self.name

    def concerns(self, candidate: Candidate) -> bool:
        """Whether the user can choose the value of this item."""
        return self.library in ("", candidate.library)

    def value(self, candidate: Candidate) -> object:
        """What an item has here, to compare it with others."""
        if self.name == TYPE_PART:
            return candidate.item.type
        if self.name == CREATORS_PART:
            return tuple((each.role, each.family, each.given) for each in candidate.item.creators)
        return candidate.item.fields.get(candidate.fields().get(self.name, ""), "")

    def first(self, candidates: Sequence[Candidate]) -> Candidate:
        """The first item that has something here, or else the first one."""
        own = [each for each in candidates if self.concerns(each)]
        return next((each for each in own if self.value(each)), own[0])


def parts_of(candidates: Sequence[Candidate]) -> list[ComparedPart]:
    """Everything that at least one of the items has, in the order of the form."""
    order: dict[str, None] = {}
    for each in candidates:
        info = each.schema.types.get(each.item.type)
        known = {_general(name, each.item.type, each.schema): None for name in (info.fields if info else ())}
        order |= known | dict.fromkeys(each.fields())
    used = {name for each in candidates for name in each.fields()}
    libraries = list(dict.fromkeys(each.library for each in candidates))
    result = [ComparedPart(TYPE_PART), ComparedPart(CREATORS_PART)]
    for name in order:
        if name in OF_THE_COPY:
            result += [
                ComparedPart(name, library)
                for library in libraries
                if any(each.library == library and name in each.fields() for each in candidates)
            ]
        elif name in used:
            result.append(ComparedPart(name))
    return result


# What users see


class Person(BaseModel):
    """A name with its role."""

    name: str
    role: dict[str, str]
    """By language. Empty if it is the usual one of the type"""
    entity: str = ""
    """The name that belongs to the identifiers"""
    pids: list[str] = []


class ComparedValue(BaseModel):
    """What an item has in a line of the comparison."""

    text: str = ""
    labels: dict[str, str] = {}
    """By language, instead of the text"""
    persons: list[Person] = []
    """Instead of the text"""
    entity: str = ""
    """The name that belongs to the identifiers"""
    pids: list[str] = []
    """Entries of authority files for which the text stands"""
    can_choose: bool = True
    same_as: int = 0
    """Number of the first item with the same value"""


class ComparedRow(BaseModel):
    """A line of the comparison."""

    id: str
    name: str
    labels: dict[str, str]
    """By language"""
    values: list[ComparedValue]
    """In the order of the items"""
    chosen: int
    """Number of the item whose value is suggested"""
    missing: dict[str, list[str]]
    """The types that have no such field, by library"""


def rows_of(candidates: Sequence[Candidate]) -> list[ComparedRow]:
    """The lines in which the items differ."""
    rows = []
    for part in parts_of(candidates):
        values = [part.value(each) for each in candidates]
        concerned = [value for each, value in zip(candidates, values, strict=True) if part.concerns(each)]
        if len(set(concerned)) < 2:
            continue
        rows.append(
            ComparedRow(
                id=part.id,
                name=part.name,
                labels=labels_of(part, candidates),
                values=[
                    shown_value(part, each).model_copy(
                        update={"can_choose": part.concerns(each), "same_as": values.index(part.value(each))}
                    )
                    for each in candidates
                ],
                chosen=candidates.index(part.first(candidates)),
                missing=_missing(part, candidates),
            )
        )
    return rows


def shown_value(part: ComparedPart, candidate: Candidate) -> ComparedValue:
    """What an item has here, for users."""
    schema, item = candidate.schema, candidate.item
    if part.name == TYPE_PART:
        labels = {language: each.types.get(item.type, item.type) for language, each in schema.labels.items()}
        return ComparedValue(text=item.type, labels=labels)
    if part.name == CREATORS_PART:
        info = schema.types.get(item.type)
        usual = info.creators[0] if info and info.creators else ""
        persons = [
            Person(
                name=", ".join(filter(None, [each.family, each.given])),
                role={}
                if each.role == usual
                else {language: names.creators.get(each.role, each.role) for language, names in schema.labels.items()},
                entity=each.name if each.pids else "",
                pids=each.pids,
            )
            for each in item.creators
        ]
        return ComparedValue(persons=persons)
    name = candidate.fields().get(part.name, "")
    return ComparedValue(text=str(part.value(candidate)), entity=item.names.get(name, ""), pids=item.pids.get(name, []))


def labels_of(part: ComparedPart, candidates: Sequence[Candidate]) -> dict[str, str]:
    """What to call a field, by language. Empty for the type and the persons."""
    for each in candidates:
        name = each.fields().get(part.name)
        if name and part.concerns(each):
            return {language: labels.fields.get(name, name) for language, labels in each.schema.labels.items()}
    return {}


def _missing(part: ComparedPart, candidates: Sequence[Candidate]) -> dict[str, list[str]]:
    if part.name == TYPE_PART:
        return {}
    types = sorted({each.item.type for each in candidates})
    schemas = {each.library: each.schema for each in candidates if part.concerns(each)}

    def has(schema: Schema, item_type: str) -> bool:
        if part.name == CREATORS_PART:
            return bool(schema.types[item_type].creators)
        return schema.field_for(item_type, part.name) is not None

    return {
        library: missing
        for library, schema in schemas.items()
        if (missing := [each for each in types if each in schema.types and not has(schema, each)])
    }


# Merging


def merged_content(
    kept: Candidate,
    others: Sequence[Candidate],
    candidates: Sequence[Candidate],
    choices: Mapping[str, int],
    *,
    takes_over: bool,
) -> ItemChange:
    """What the remaining item of a library gets, without its statements.

    Args:
        kept: The item
        others: Those of the same library that are merged into it
        candidates: All items, also those in other libraries
        choices: The number of the item whose value the user wants, by the ID of the part
        takes_over: Whether it gets the chosen values. Otherwise, only its gaps are filled from `others`
    """
    own = [kept, *others]
    sources = [*own, *(each for each in candidates if each not in own)] if takes_over else own

    def source(part: ComparedPart) -> Candidate:
        number = choices.get(part.id)
        if number is not None and (takes_over or part.library):
            return candidates[number]
        return part.first(candidates if takes_over and not part.library else own)

    schema, item = kept.schema, kept.item
    parts = [part for part in parts_of(sources) if part.library in ("", kept.library)]
    wanted = source(ComparedPart(TYPE_PART)).item.type if takes_over else item.type
    item_type = wanted if wanted in schema.types else item.type
    info = schema.types.get(item_type)

    fields: dict[str, str] = {}
    pids: dict[str, list[str]] = {}
    for part in parts:
        if part.name in (TYPE_PART, CREATORS_PART):
            continue
        name = schema.field_for(item_type, part.name)
        if name is None or name in fields:
            continue  # The window has warned the user
        chosen = source(part)
        fields[name] = str(part.value(chosen))
        if schema.identifiers and schema.fields[name].names:
            same = [each for each in [chosen, *sources] if part.value(each) == fields[name]]
            pids[name] = _together([each.item.pids.get(each.fields().get(part.name, ""), []) for each in same])
    if item_type != item.type:
        fields = dict.fromkeys(item.fields, "") | fields

    creators = [
        creator.model_copy(
            update={
                "role": creator.role if info is None or creator.role in info.creators else info.creators[0],
                "pids": _links(creator, sources) if schema.identifiers else [],
            }
        )
        for creator in (
            Creator(**each.model_dump(exclude={"name"})) for each in source(ComparedPart(CREATORS_PART)).item.creators
        )
        if info is None or info.creators
    ]
    if item_type == item.type and source(ComparedPart(CREATORS_PART)) == kept:
        # Another system can know more roles than its schema
        creators = [new.model_copy(update={"role": old.role}) for new, old in zip(creators, item.creators, strict=True)]
    return ItemChange(
        key=item.key,
        version=item.version,
        type=item_type,
        fields=fields,
        pids=pids,
        creators=creators,
        tags=list(dict.fromkeys(tag for each in own for tag in each.item.tags)),
        folders=list(dict.fromkeys(folder for each in own for folder in each.item.folders)),
    )


def _links(creator: Creator, sources: Sequence[Candidate]) -> list[str]:
    """The links that a name has in any of the items. It counts only if it is there once, or else it could be two persons."""
    found = [creator.pids]
    for each in sources:
        same = [other for other in each.item.creators if (other.family, other.given) == (creator.family, creator.given)]
        if len(same) == 1:
            found.append(same[0].pids)
    return _together(found)


def _together(lists: Sequence[Sequence[str]]) -> list[str]:
    result: list[str] = []
    for pids in lists:
        result += new_pids([pid for pid in pids if pid not in result], result)
    return result
