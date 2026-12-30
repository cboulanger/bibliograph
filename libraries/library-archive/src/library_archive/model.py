"""What an archive contains, and its form in JSON.

Items have the form of Zotero's web API. What Zotero does not know is in the property `bibliograph` of an item.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from .errors import ArchiveError

type Json = None | bool | int | float | str | list[Json] | dict[str, Json]

FORMAT = "bibliograph-library"
VERSION = 1
"""Increase it if older programs would read a new archive wrongly"""

OWN = "bibliograph"
GENERAL = frozenset(
    {
        "key",
        "itemType",
        "parentItem",
        "creators",
        "tags",
        "collections",
        "relations",
        "deleted",
        "dateAdded",
        "dateModified",
        "linkMode",
        "contentType",
        "md5",
        OWN,
    }
)
"""Properties that are not fields of the item"""


@dataclass(frozen=True)
class Folder:
    """A folder."""

    key: str
    name: str
    parent: str | None = None
    """Key of the folder that contains it"""


@dataclass(frozen=True)
class Name:
    """What the library itself knows about a person, an organization, a journal or a place."""

    pid: str
    """Persistent identifier, a URI"""
    kind: str
    name: str
    note: str = ""


@dataclass(frozen=True)
class Creator:
    """Somebody who has contributed to an item."""

    role: str
    family: str
    """Family name, or the whole name if `given` is None"""
    given: str | None = None
    pids: list[str] = field(default_factory=list)
    """Persistent identifiers"""


@dataclass(frozen=True)
class File:
    """The file of an attachment."""

    name: str
    media_type: str
    md5: str = ""
    """The writer calculates it"""


@dataclass(frozen=True)
class Item:
    """An item, a note or an attachment."""

    key: str
    type: str
    """As in Zotero, for example `journalArticle`"""
    created: str
    modified: str
    """Time in UTC, in ISO format"""
    parent: str | None = None
    """Key of the item that a note or an attachment belongs to"""
    fields: dict[str, str] = field(default_factory=dict)
    pids: dict[str, list[str]] = field(default_factory=dict)
    """Persistent identifiers of fields that contain a name"""
    creators: list[Creator] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    folders: list[str] = field(default_factory=list)
    statements: list[Json] = field(default_factory=list)
    """Statements of a knowledge graph. This package passes them on as they are"""
    trashed: bool = False
    file: File | None = None


@dataclass(frozen=True)
class Numbers:
    """How many objects an archive has."""

    folders: int
    names: int
    items: int
    """With notes and attachments"""
    files: int


@dataclass(frozen=True)
class Manifest:
    """What an archive says about itself."""

    library_id: str
    library_name: str
    created: str
    numbers: Numbers
    parts: list[str]
    """What programs have added, by the names of these parts"""


def folder_to_json(folder: Folder) -> dict[str, Json]:
    """The line of a folder."""
    return {"key": folder.key, "name": folder.name, "parentCollection": folder.parent or False}


def folder_from_json(data: Mapping[str, Json]) -> Folder:
    """The folder in a line."""
    return Folder(_text(data, "key"), _text(data, "name"), _optional(data, "parentCollection"))


def name_to_json(name: Name) -> dict[str, Json]:
    """The line of a name."""
    return {"pid": name.pid, "kind": name.kind, "name": name.name, "note": name.note}


def name_from_json(data: Mapping[str, Json]) -> Name:
    """The name in a line."""
    return Name(_text(data, "pid"), _text(data, "kind"), _text(data, "name"), _text(data, "note", ""))


def item_to_json(item: Item) -> dict[str, Json]:
    """The line of an item."""
    if clash := GENERAL & item.fields.keys():
        raise ValueError(f"An item cannot have a field '{min(clash)}'")
    data: dict[str, Json] = {"key": item.key, "itemType": item.type}
    if item.parent:
        data["parentItem"] = item.parent
    data |= item.fields
    if item.type == "attachment":
        data["linkMode"] = "imported_file" if item.file else "linked_url"
    if item.file:
        # `filename` can be among the fields too. The name of the file counts
        data |= {"filename": item.file.name, "contentType": item.file.media_type, "md5": item.file.md5}
    if item.creators:
        data["creators"] = [_creator_to_json(creator) for creator in item.creators]
    data["tags"] = [{"tag": tag} for tag in item.tags]
    if not item.parent:
        data["collections"] = list(item.folders)
    if item.trashed:
        data["deleted"] = True
    data |= {"dateAdded": item.created, "dateModified": item.modified}
    own: dict[str, Json] = {}
    if item.pids:
        own["pids"] = {name: list(pids) for name, pids in item.pids.items()}
    if any(creator.pids for creator in item.creators):
        own["creators"] = [list(creator.pids) for creator in item.creators]
    if item.statements:
        own["statements"] = item.statements
    if own:
        data[OWN] = own
    return data


def item_from_json(data: Mapping[str, Json]) -> Item:
    """The item in a line."""
    fields = {}
    for name, value in data.items():
        if name not in GENERAL:
            if not isinstance(value, str):
                raise ArchiveError(f"The field '{name}' is not a text")
            fields[name] = value
    own = _object(data, OWN)
    pids_of_creators = own.get("creators") or [[] for _ in _list(data, "creators")]
    if not isinstance(pids_of_creators, list) or len(pids_of_creators) != len(_list(data, "creators")):
        raise ArchiveError("The identifiers of the names do not fit the names")
    has_file = "md5" in data
    return Item(
        key=_text(data, "key"),
        type=_text(data, "itemType"),
        created=_text(data, "dateAdded"),
        modified=_text(data, "dateModified"),
        parent=_optional(data, "parentItem"),
        fields=fields,
        pids={name: _texts(pids) for name, pids in _object(own, "pids").items()},
        creators=[
            _creator_from_json(creator, _texts(pids))
            for creator, pids in zip(_list(data, "creators"), pids_of_creators, strict=True)
        ],
        tags=[_text(_as_object(tag), "tag") for tag in _list(data, "tags")],
        folders=_texts(data.get("collections", [])),
        statements=_list(own, "statements"),
        trashed=bool(data.get("deleted")),
        file=File(_text(data, "filename"), _text(data, "contentType", ""), _text(data, "md5")) if has_file else None,
    )


def _creator_to_json(creator: Creator) -> dict[str, Json]:
    if creator.given is None:
        return {"creatorType": creator.role, "name": creator.family}
    return {"creatorType": creator.role, "firstName": creator.given, "lastName": creator.family}


def _creator_from_json(data: Json, pids: list[str]) -> Creator:
    creator = _as_object(data)
    role = _text(creator, "creatorType")
    if "name" in creator:
        return Creator(role, _text(creator, "name"), None, pids)
    return Creator(role, _text(creator, "lastName", ""), _text(creator, "firstName", ""), pids)


def manifest_to_json(manifest: Manifest) -> dict[str, Json]:
    """The content of `manifest.json`."""
    numbers = manifest.numbers
    return {
        "format": FORMAT,
        "version": VERSION,
        "library": {"id": manifest.library_id, "name": manifest.library_name},
        "created": manifest.created,
        "numbers": {
            "folders": numbers.folders,
            "names": numbers.names,
            "items": numbers.items,
            "files": numbers.files,
        },
        "parts": list(manifest.parts),
    }


def manifest_from_json(value: Json) -> Manifest:
    """Read `manifest.json`.

    Raises:
        ArchiveError: If this is something else, or a newer version
    """
    data = _as_object(value)
    version = data.get("version")
    if data.get("format") != FORMAT or not isinstance(version, int):
        raise ArchiveError("This is not the archive of a library")
    if version > VERSION:
        raise ArchiveError("This archive was made by a newer version of the program. Please update this one")
    library, numbers = _object(data, "library"), _object(data, "numbers")
    return Manifest(
        library_id=_text(library, "id"),
        library_name=_text(library, "name"),
        created=_text(data, "created"),
        numbers=Numbers(*(_number(numbers, name) for name in ("folders", "names", "items", "files"))),
        parts=_texts(data.get("parts", [])),
    )


# Values that somebody else has written


def _wrong(name: str) -> ArchiveError:
    return ArchiveError(f"The archive is damaged: '{name}' is missing or has a wrong form")


def _text(data: Mapping[str, Json], name: str, default: str | None = None) -> str:
    value = data.get(name, default)
    if not isinstance(value, str):
        raise _wrong(name)
    return value


def _optional(data: Mapping[str, Json], name: str) -> str | None:
    """A key. Zotero writes false if there is none."""
    return _text(data, name) if data.get(name) else None


def _number(data: Mapping[str, Json], name: str) -> int:
    value = data.get(name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise _wrong(name)
    return value


def _list(data: Mapping[str, Json], name: str) -> list[Json]:
    value = data.get(name, [])
    if not isinstance(value, list):
        raise _wrong(name)
    return value


def _texts(value: Json) -> list[str]:
    if not isinstance(value, list):
        raise _wrong("list")
    texts = [each for each in value if isinstance(each, str)]
    if len(texts) < len(value):
        raise _wrong("list")
    return texts


def _as_object(value: Json) -> dict[str, Json]:
    if not isinstance(value, dict):
        raise _wrong("object")
    return value


def _object(data: Mapping[str, Json], name: str) -> dict[str, Json]:
    return _as_object(data.get(name, {}))
