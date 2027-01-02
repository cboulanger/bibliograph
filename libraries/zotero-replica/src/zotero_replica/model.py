"""The objects of a Zotero library, and how two versions of an object are combined.

Objects are the JSON objects of Zotero's web API (the part `data`), so nothing that Zotero knows is lost.
"""

import secrets
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from itertools import pairwise

from zotero_storage import KEY_LETTERS

type Json = str | int | float | bool | None | list[Json] | dict[str, Json]
type Data = dict[str, Json]
"""The part `data` of an object in Zotero's web API, with `key`, but without `version`"""

FILE_LINK_MODES = frozenset({"imported_file", "imported_url", "embedded_image"})
"""Kinds of attachments whose file belongs to the library. Others are links"""


class Kind(StrEnum):
    """Kinds of objects."""

    COLLECTION = "collection"
    SEARCH = "search"
    """A saved search. Searches are only downloaded"""
    ITEM = "item"

    @property
    def parent_field(self) -> str:
        """The property with the key of the object above."""
        return "parentCollection" if self is Kind.COLLECTION else "parentItem"


@dataclass(frozen=True)
class Author:
    """A user of Zotero who has worked in a library."""

    number: int
    """Never changes, other than the name"""
    name: str
    address: str
    """Of the page about the user at zotero.org, or empty"""


@dataclass(frozen=True)
class Authorship:
    """Who has created an item and who has changed it last, as Zotero knows it. Others who have changed it are not known."""

    creator: Author | None = None
    editor: Author | None = None
    """None: nobody but the creator, or it is not known"""
    edited: str = ""
    """Time of the last change, in the form of `dateModified`. Empty if it is not known"""


@dataclass(frozen=True)
class LibraryId:
    """The library of a user or of a group."""

    kind: str
    """`user` or `group`"""
    number: int

    @classmethod
    def parse(cls, text: str) -> "LibraryId":
        """Read `groups/123`, `users/123`, or the address of a group on zotero.org.

        Raises:
            ValueError: If the text is something else
        """
        parts = [part for part in text.strip().lower().replace(":", "/").split("/") if part]
        for kind, number in pairwise(parts):
            if kind in ("group", "groups", "user", "users") and number.isascii() and number.isdecimal():
                return cls(kind.removesuffix("s"), int(number))
        raise ValueError("The library is given as 'groups/<number>' or 'users/<number>'")

    @property
    def path(self) -> str:
        """The library in addresses of the web API."""
        return f"{self.kind}s/{self.number}"


def new_key() -> str:
    """A random key for an object. Zotero accepts keys that clients have chosen."""
    return "".join(secrets.choice(KEY_LETTERS) for _ in range(8))


def now() -> str:
    """The time as Zotero writes it."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parent_of(kind: Kind, data: Mapping[str, Json]) -> str | None:
    """Key of the object that this one belongs to."""
    parent = data.get(kind.parent_field)
    return parent if isinstance(parent, str) and parent else None


def text_of(data: Mapping[str, Json], name: str) -> str:
    """A property that is a text, or an empty text."""
    value = data.get(name)
    return value if isinstance(value, str) else ""


def has_file(data: Mapping[str, Json]) -> bool:
    """Whether an item is an attachment with a file of its own."""
    return data.get("itemType") == "attachment" and data.get("linkMode") in FILE_LINK_MODES


# Zotero leaves out some properties if they are empty, so these are the same as a missing property
def _is_empty(value: Json) -> bool:
    return value is None or value is False or value == 0 or value == "" or value == [] or value == {}


_UNIMPORTANT = frozenset({"version", "dateModified"})


def _comparable(value: Json) -> object:
    """Tags, collections and related items have no order."""
    if isinstance(value, list) and all(isinstance(each, dict) and "tag" in each for each in value):
        return {_member(each) for each in value}
    return value


def _same(name: str, left: Json, right: Json) -> bool:
    if _is_empty(left) and _is_empty(right):
        return True
    if name == "collections" and isinstance(left, list) and isinstance(right, list):
        return {str(each) for each in left} == {str(each) for each in right}
    return _comparable(left) == _comparable(right)


def differences(left: Mapping[str, Json], right: Mapping[str, Json]) -> list[str]:
    """The properties that differ, apart from the version and the time of the last change."""
    names = [*left, *(name for name in right if name not in left)]
    return [name for name in names if name not in _UNIMPORTANT and not _same(name, left.get(name), right.get(name))]


_SETS = ("tags", "collections")
_OF_FILE = ("md5", "mtime")
"""They describe the file that Zotero has. `Files` knows whether there is another one here"""


@dataclass(frozen=True)
class Merged:
    """The result of combining two versions."""

    data: Data
    conflicts: tuple[str, ...]
    """Properties that both sides have changed in different ways. `data` contains the local value"""


type Combine = Callable[[str, Data, Data, Data], Json]
"""Combines a property that both sides have changed, for applications that store something of their own in an object. The arguments
are the name of the property, and the object before the changes, here and in Zotero. None: it is a conflict"""


def merge(
    base: Mapping[str, Json],
    local: Mapping[str, Json],
    remote: Mapping[str, Json],
    combine: Combine = lambda name, base, local, remote: None,
) -> Merged:
    """Combine the changes that two sides have made to the same version of an object.

    Tags, collections and relations are combined one by one, all other properties as a whole, unless `combine` can do more.
    """
    mine, theirs = set(differences(base, local)), set(differences(base, remote))
    data = dict(remote)
    conflicts = []
    type_changed = "itemType" in mine | theirs
    for name in sorted(mine):
        value = local.get(name)
        if name in theirs and not _same(name, value, remote.get(name)):
            if name in _SETS:
                value = _merge_lists(base.get(name), value, remote.get(name))
            elif name == "relations":
                value = _merge_relations(base.get(name), value, remote.get(name))
            elif name in _OF_FILE:
                value = remote.get(name)
            elif (combined := combine(name, dict(base), dict(local), dict(remote))) is not None:
                value = combined
            else:
                conflicts.append(name)
        _set(data, name, value)
    if type_changed and mine and theirs and differences(local, remote):
        # The fields of different types cannot be mixed
        return Merged(dict(local), tuple(sorted(mine | theirs)))
    if mine and "dateModified" in remote:
        data["dateModified"] = max(text_of(local, "dateModified"), text_of(remote, "dateModified"))
    return Merged(data, tuple(conflicts))


def _set(data: Data, name: str, value: Json) -> None:
    if value is None:
        data.pop(name, None)
    else:
        data[name] = value


def _member(value: Json) -> str:
    """What makes an entry of a list unique. A tag is the same with and without its type, `1` for automatic tags."""
    return str(value["tag"]) if isinstance(value, dict) and "tag" in value else str(value)


def _merge_lists(base: Json, local: Json, remote: Json) -> list[Json]:
    before, mine, theirs = (
        {_member(each): each for each in (value if isinstance(value, list) else [])} for value in (base, local, remote)
    )
    kept = [each for member, each in theirs.items() if member in mine or member not in before]
    return kept + [each for member, each in mine.items() if member not in theirs and member not in before]


def _merge_relations(base: Json, local: Json, remote: Json) -> dict[str, Json]:
    before, mine, theirs = (value if isinstance(value, dict) else {} for value in (base, local, remote))
    result: dict[str, Json] = {}
    for name in [*theirs, *(name for name in mine if name not in theirs)]:
        entries = _merge_lists(*(_as_list(each.get(name)) for each in (before, mine, theirs)))
        if entries:
            result[name] = entries[0] if len(entries) == 1 else entries
    return result


def _as_list(value: Json) -> list[Json]:
    return value if isinstance(value, list) else [] if value is None else [value]


def patch(data: Mapping[str, Json], base: Mapping[str, Json] | None) -> Data:
    """What to send to Zotero, which leaves alone what a request does not mention.

    Args:
        data: The object as it should be
        base: The object as Zotero has it. None: it does not exist there
    """
    complete = {name: value for name, value in data.items() if name != "version"}
    if base is None or base.get("itemType") != data.get("itemType"):
        return complete
    changed: Data = {"key": data["key"]}
    for name in differences(base, data):
        changed[name] = data[name] if name in data else _empty_like(name, base[name])
    if "dateModified" in data:
        changed["dateModified"] = data["dateModified"]
    if "parentItem" in changed or "collections" in changed:
        # Zotero checks both together
        changed.setdefault("itemType", data["itemType"])
    return changed


def _empty_like(name: str, value: Json) -> Json:
    if name in ("parentItem", "parentCollection", "deleted", "inPublications"):
        return False
    return [] if isinstance(value, list) else {} if isinstance(value, dict) else ""
