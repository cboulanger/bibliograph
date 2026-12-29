"""Adapts items from other services and libraries to the types, fields and names of a library."""

from collections.abc import Iterable, Sequence

from bibliograph.library_api import Creator, Item, ItemChange, LibraryContent, Schema


def title_of(item: ItemChange) -> str:
    """What to call an item in lists and messages."""
    return item.fields.get("title") or item.type or ""


def adapt(item: ItemChange, schema: Schema) -> ItemChange | None:
    """A new item for a library with this schema, or None if it has no such type.

    General fields become those of the type, for example `publicationTitle` the `bookTitle` of a chapter. What the type
    has no field for is kept in the field `extra`, one line for each, as Zotero does.
    """
    kind = item.type or ""
    info = schema.types.get(kind)
    if info is None:
        return None
    fields: dict[str, str] = {}
    pids: dict[str, list[str]] = {}
    rest: list[str] = []
    # Exact names first, because two names can stand for the same field
    for name, text in sorted(item.fields.items(), key=lambda entry: entry[0] not in info.fields):
        field = name if name in info.fields else schema.field_for(kind, name)
        if name == "extra" or not text:
            continue
        if field is None or field in fields:
            rest.append(f"{name}: {text}")
            continue
        fields[field] = text
        if item.pids.get(name) and schema.fields[field].names:
            pids[field] = item.pids[name]
    if "extra" in info.fields:
        extra = "\n".join([*filter(None, [item.fields.get("extra")]), *rest])
        if extra:
            fields["extra"] = extra
    creators = [
        Creator(
            role=creator.role if creator.role in info.creators else info.creators[0],
            family=creator.family,
            given=creator.given,
            pids=creator.pids,
        )
        for creator in item.creators or []
        if info.creators
    ]
    return ItemChange(
        type=kind,
        fields=fields,
        pids=pids,
        creators=creators,
        tags=item.tags or [],
        statements=item.statements if schema.statements else None,
    )


def new_pids(pids: Iterable[str], known: Sequence[str]) -> list[str]:
    """Those identifiers that a name can get in addition to others.

    Another entry of the same authority file would stand for somebody else, so the known one stays.
    """
    files = {_authority_file(pid) for pid in known}
    return [pid for pid in pids if _authority_file(pid) not in files]


def _authority_file(pid: str) -> str:
    address = pid.rstrip("/")
    return address.rpartition("/")[0] or address.rpartition(":")[0]


def copy_names(items: Iterable[Item], source: LibraryContent, target: LibraryContent) -> None:
    """Copy the names that a library knows for the identifiers in items, unless the target has its own."""
    used = {pid for item in items for pids in item.pids.values() for pid in pids}
    used |= {pid for item in items for creator in item.creators for pid in creator.pids}
    if used and target.schema.identifiers:
        known = {entity.pid for entity in target.entities()}
        for entity in source.entities():
            if entity.pid in used - known:
                target.save_entity(entity)
