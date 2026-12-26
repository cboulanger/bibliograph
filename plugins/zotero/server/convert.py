"""Translates between the objects of Zotero's web API and those of Bibliograph.

Bibliograph knows less than Zotero, for example nothing about automatic tags. So a change is always applied to
the present object of Zotero, and touches only what is different in Bibliograph. For statements, see `relations`.
"""

from collections.abc import Collection, Sequence

from bibliograph.plugin_api import Creator, FieldInfo, ItemContent, Labels, Schema
from zotero_replica import Data, Json

from .relations import is_relations_note

HIDDEN_TYPES = frozenset({"annotation"})
"""Bibliograph does not show the annotations of PDF files. They stay in Zotero and in the local copy"""

FILE_NAME = "filename"
_FILE_NAME_LABELS = {"en": "File name", "de": "Dateiname"}
_GENERAL = frozenset(
    {
        "key",
        "itemType",
        "tags",
        "collections",
        "relations",
        "dateAdded",
        "dateModified",
        "parentItem",
        "deleted",
        "inPublications",
    }
)
"""Properties that all types have"""


def zotero_schema(schema: Schema, *, identifiers: bool) -> Schema:
    """The schema of Zotero libraries: the built-in one, which comes from Zotero, with the names of files."""
    types = dict(schema.types)
    attachment = types["attachment"]
    types["attachment"] = attachment.model_copy(update={"fields": [*attachment.fields, FILE_NAME]})
    labels: dict[str, Labels] = {
        language: texts.model_copy(
            update={"fields": {**texts.fields, FILE_NAME: _FILE_NAME_LABELS.get(language, _FILE_NAME_LABELS["en"])}}
        )
        for language, texts in schema.labels.items()
    }
    return Schema(
        types=types,
        fields={**schema.fields, FILE_NAME: FieldInfo()},
        labels=labels,
        identifiers=identifiers,
    )


def is_shown(data: Data) -> bool:
    """Whether Bibliograph shows an item as such."""
    return data.get("itemType") not in HIDDEN_TYPES and not is_relations_note(data)


def shown_folders(folders: Sequence[Data]) -> set[str]:
    """The keys of the folders that Bibliograph shows: neither they nor those above them are in the trash or missing."""
    below: dict[str, list[str]] = {}
    for data in folders:
        if not data.get("deleted"):
            below.setdefault(str(data.get("parentCollection") or ""), []).append(str(data["key"]))
    shown: set[str] = set()
    waiting = below.get("", [])
    while waiting:
        shown.update(waiting)
        waiting = [key for above in waiting for key in below.get(above, [])]
    return shown


def title_of(data: Data, schema: Schema) -> str:
    """The title of an item, whatever the field is called."""
    value = data.get(schema.field_for(str(data.get("itemType", "")), "title") or "title")
    return value if isinstance(value, str) else ""


def to_content(data: Data, schema: Schema) -> ItemContent:
    """An item of Zotero in the form of Bibliograph, without its statements."""
    item_type = str(data.get("itemType", ""))
    info = schema.types.get(item_type)
    fields = {}
    for name in info.fields if info else ():
        value = data.get(name)
        if isinstance(value, str) and value:
            fields[name] = value
    parent = data.get("parentItem")
    return ItemContent(
        type=item_type,
        parent=parent if isinstance(parent, str) and parent else None,
        fields=fields,
        creators=[creator for each in _objects(data.get("creators")) if (creator := _to_creator(each))],
        tags=list(dict.fromkeys(tag for each in _objects(data.get("tags")) if (tag := str(each.get("tag", ""))))),
        folders=sorted(set(_texts(data.get("collections")))),
        trashed=bool(data.get("deleted")),
    )


def from_content(data: Data | None, content: ItemContent, schema: Schema, visible_folders: Collection[str]) -> Data:
    """Apply a change to an item of Zotero.

    Args:
        data: The present item. None: a new one
        content: The item as Bibliograph wants it, complete
        schema: Types and fields
        visible_folders: The folders that Bibliograph knows. The item stays in others, such as those in the trash
    """
    before = to_content(data, schema) if data is not None else ItemContent(type="")
    result: Data = dict(data or {})
    info = schema.types.get(content.type)
    if before.type != content.type:
        # Zotero refuses fields that the type does not have
        result = {name: value for name, value in result.items() if name in _GENERAL}
        before = ItemContent(type=content.type, tags=before.tags, folders=before.folders, parent=before.parent)
        before.trashed = to_content(result, schema).trashed
    result["itemType"] = content.type
    for name in dict.fromkeys([*before.fields, *content.fields]):
        # Bibliograph cannot rename files
        if before.fields.get(name) != content.fields.get(name) and name != FILE_NAME:
            result[name] = content.fields.get(name, "")
    if content.creators != before.creators and info and info.creators:
        result["creators"] = [_from_creator(creator) for creator in content.creators]
    if content.tags != before.tags:
        known = {str(each.get("tag")): each for each in _objects(result.get("tags"))}
        result["tags"] = [known.get(tag, {"tag": tag}) for tag in content.tags]
    if content.parent != before.parent:
        result["parentItem"] = content.parent or False
    if content.trashed != before.trashed:
        result["deleted"] = content.trashed
    if content.parent is None and set(content.folders) != set(before.folders):
        present = _texts(result.get("collections"))
        hidden = [key for key in present if key not in visible_folders]
        folders: list[Json] = [*(key for key in present if key in content.folders), *hidden]
        result["collections"] = folders + [key for key in content.folders if key not in folders]
    if data is None:
        if content.type == "attachment":
            # Files are added in another way, so this is a link. Bibliograph has no other kind
            result["linkMode"] = "linked_url"
        result.setdefault("tags", [])
        if content.parent is None:
            result.setdefault("collections", [])
    return result


def _to_creator(data: Data) -> Creator | None:
    role = str(data.get("creatorType", ""))[:100]
    if data.get("name"):
        return Creator(role=role, family=str(data["name"])[:1000])
    family, given = (str(data.get(name) or "")[:1000] for name in ("lastName", "firstName"))
    return Creator(role=role, family=family, given=given) if family or given else None


def _from_creator(creator: Creator) -> Data:
    if creator.given is None:
        return {"creatorType": creator.role, "name": creator.family}
    return {"creatorType": creator.role, "firstName": creator.given, "lastName": creator.family}


def _objects(value: Json) -> list[Data]:
    return [each for each in value if isinstance(each, dict)] if isinstance(value, list) else []


def _texts(value: Json) -> list[str]:
    return [each for each in value if isinstance(each, str)] if isinstance(value, list) else []
