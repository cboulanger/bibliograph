"""Finds out in which parts a record differs from an item.

Differences only in the way of writing do not count, such as `1-3` and `1–3`. Names are never guessed: a link of a name is
offered only if the printed name is the same.
"""

import unicodedata
from collections.abc import Sequence
from enum import StrEnum
from typing import Any

from bibliograph.plugin_api import Creator, Item, ItemChange, Schema, adapt, doi_of, sort_text
from pydantic import BaseModel, JsonValue

from .searching import isbns_of

LEFT_OUT = frozenset({"extra", "libraryCatalog", "accessDate", "archive", "archiveLocation", "callNumber", "rights"})
"""What describes a copy or a catalogue, and not the publication"""
_DASHES = str.maketrans(
    dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2212", "-") | dict.fromkeys("“”„«»", '"') | {"’": "'"}
)
_LANGUAGES = (
    ("de", "deu", "ger"),
    ("en", "eng"),
    ("fr", "fra", "fre"),
    ("it", "ita"),
    ("es", "spa"),
    ("pt", "por"),
    ("nl", "nld", "dut"),
    ("la", "lat"),
    ("el", "ell", "gre"),
    ("ru", "rus"),
    ("pl", "pol"),
    ("cs", "ces", "cze"),
    ("hu", "hun"),
    ("sv", "swe"),
    ("da", "dan"),
    ("no", "nor"),
    ("fi", "fin"),
    ("tr", "tur"),
    ("ja", "jpn"),
    ("zh", "zho", "chi"),
)
"""Codes for the same language in ISO 639"""


class DifferenceKind(StrEnum):
    """What a difference is about."""

    FIELD = "field"
    CREATORS = "creators"
    LINKS = "links"
    """Links of names with entries of authority files. The printed names stay as they are"""


class PartChange(BaseModel):
    """The value of a part of the item before and after, see `Draft` in the client of `references`."""

    before: JsonValue
    after: JsonValue


class NewLinks(BaseModel):
    """Links that the record has for a name."""

    name: str
    pids: list[str]


class Difference(BaseModel):
    """One line of the comparison."""

    kind: DifferenceKind
    name: str
    """The field, or `creators`"""
    mine: str = ""
    theirs: str = ""
    links: list[NewLinks] = []
    """Only for `links`"""
    is_selected: bool
    """Whether the item has nothing there, so that nothing gets lost"""
    parts: dict[str, PartChange]
    """What changes if the user takes it over. With several lines for the same part, the last one counts"""


def compare(item: Item, record: ItemChange, schema: Schema) -> list[Difference]:
    """The differences, in the order of the form.

    Args:
        item: As it is in the library
        record: As the database has supplied it
        schema: That of the library
    """
    # The fields are those of the type that the item has in the library
    adapted = adapt(record.model_copy(update={"type": item.type}), schema)
    if adapted is None:
        return []
    links = _links_of_creators(item, adapted) if schema.identifiers else None
    persons = _creators(item, adapted, schema)
    # The names of the record have their links already, so they come after the links alone
    result = [each for each in (links, persons) if each]
    names = [name for name in schema.types[item.type].fields if name in adapted.fields and name not in LEFT_OUT]
    for name in names:
        result += _field(name, item, adapted, schema)
    return result


def _field(name: str, item: Item, record: ItemChange, schema: Schema) -> list[Difference]:
    mine, theirs = item.fields.get(name, ""), record.fields[name]
    known = item.pids.get(name, [])
    pids = [pid for pid in record.pids.get(name, []) if schema.identifiers and _is_new(pid, known)]
    link = PartChange(before=list(known), after=[*known, *pids])
    if is_equal(name, mine, theirs):
        if not pids:
            return []
        parts = {f"pid:{name}": link}
        links = [NewLinks(name=theirs, pids=pids)]
        return [Difference(kind=DifferenceKind.LINKS, name=name, links=links, is_selected=True, parts=parts)]
    parts = {f"field:{name}": PartChange(before=mine, after=theirs)}
    if pids and not known:
        parts[f"pid:{name}"] = link
    return [
        Difference(kind=DifferenceKind.FIELD, name=name, mine=mine, theirs=theirs, is_selected=not mine, parts=parts)
    ]


def _creators(item: Item, record: ItemChange, schema: Schema) -> Difference | None:
    theirs = record.creators or []
    if not theirs or not schema.types[item.type].creators:
        return None
    if [(each.role, _name_key(each)) for each in item.creators] == [(each.role, _name_key(each)) for each in theirs]:
        return None
    known = {_name_key(each): each.pids for each in item.creators}
    after = []
    for each in theirs:
        own = known.get(_name_key(each), [])
        pids = [*own, *(pid for pid in each.pids if _is_new(pid, own))] if schema.identifiers else []
        after.append(each.model_copy(update={"pids": pids}))
    return Difference(
        kind=DifferenceKind.CREATORS,
        name="creators",
        mine=_names(item.creators),
        theirs=_names(theirs),
        is_selected=not item.creators,
        parts={"creators": _change(item.creators, after)},
    )


def _links_of_creators(item: Item, record: ItemChange) -> Difference | None:
    """New links for names that are printed in the same way, and only once at each side."""
    theirs = record.creators or []
    their_keys, my_keys = [_name_key(each) for each in theirs], [_name_key(each) for each in item.creators]
    after = []
    added: list[NewLinks] = []
    for creator, key in zip(item.creators, my_keys, strict=True):
        pids: list[str] = []
        if my_keys.count(key) == 1 and their_keys.count(key) == 1:
            pids = [pid for pid in theirs[their_keys.index(key)].pids if _is_new(pid, creator.pids)]
        after.append(creator.model_copy(update={"pids": [*creator.pids, *pids]}))
        if pids:
            added.append(NewLinks(name=_printed(creator), pids=pids))
    if not added:
        return None
    return Difference(
        kind=DifferenceKind.LINKS,
        name="creators",
        links=added,
        is_selected=True,
        parts={"creators": _change(item.creators, after)},
    )


def _is_new(pid: str, known: Sequence[str]) -> bool:
    """Whether a name has no link with the same authority file. Another one there would stand for somebody else."""
    return _file(pid) not in {_file(each) for each in known}


def _file(pid: str) -> str:
    address = pid.rstrip("/")
    return address.rpartition("/")[0] or address.rpartition(":")[0]


def _change(before: Sequence[Creator], after: Sequence[Creator]) -> PartChange:
    def content(creators: Sequence[Creator]) -> list[Any]:
        return [each.model_dump(include=set(Creator.model_fields)) for each in creators]

    return PartChange(before=content(before), after=content(after))


def _printed(creator: Creator) -> str:
    return ", ".join(filter(None, [creator.family, creator.given]))


def _names(creators: Sequence[Creator]) -> str:
    return "; ".join(_printed(each) for each in creators)


def _name_key(creator: Creator) -> tuple[str, str]:
    """A name without spaces and full stops, so that `J.D.` and `J. D.` are the same. Accents count."""

    def key(text: str | None) -> str:
        return "".join(each for each in _plain(text or "") if each not in " .")

    return key(creator.family), key(creator.given)


# Values that say the same


def is_equal(name: str, mine: str, theirs: str) -> bool:
    """Whether the value in the record says nothing that the item does not have."""
    if name == "DOI":
        return (doi_of(mine) or mine).casefold() == (doi_of(theirs) or theirs).casefold()
    if name == "ISBN":
        return bool(mine) and set(isbns_of(theirs)) <= set(isbns_of(mine))
    if name == "ISSN":
        return bool(mine) and _numbers(theirs) <= _numbers(mine)
    if name == "language":
        return _language(mine) == _language(theirs)
    if name == "date" and mine.startswith(theirs):
        return True  # The record has only the year
    return _plain(mine) == _plain(theirs)


def _plain(text: str) -> str:
    normal = unicodedata.normalize("NFKC", text).translate(_DASHES).casefold()
    return " ".join(normal.replace(" - ", "-").split()).rstrip(" .")


def _numbers(text: str) -> set[str]:
    return set(text.upper().replace("-", "").replace(",", " ").replace(";", " ").split())


def _language(text: str) -> str:
    code = sort_text(text).partition("-")[0]
    return next((codes[0] for codes in _LANGUAGES if code in codes), code)
