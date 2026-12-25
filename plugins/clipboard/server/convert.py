"""Adapts items to the types and fields of another library."""

from bibliograph.plugin_api import Creator, Item, ItemChange, Schema


def convert(item: Item, source: Schema, target: Schema) -> tuple[ItemChange | None, list[str]]:
    """The content of an item for a library with another schema.

    Returns:
        A new item without key and folders, or None if there is no such type, and the parts that are lost
    """
    info = target.types.get(item.type)
    if info is None:
        return None, []
    fields: dict[str, str] = {}
    pids: dict[str, str | None] = {}
    lost = []

    def general(schema: Schema, name: str) -> str:
        return (schema.fields[name].base if name in schema.fields else None) or name

    # Those with the same name first, because they fit best
    for name, text in sorted(item.fields.items(), key=lambda entry: entry[0] not in info.fields):
        same = [field for field in info.fields if general(target, field) == general(source, name)]
        field = name if name in info.fields else next(iter(same), None)
        if field is None or field in fields:
            lost.append(name)
            continue
        fields[field] = text
        if name in item.pids and target.identifiers and target.fields[field].names:
            pids[field] = item.pids[name]
    creators = []
    if info.creators:
        for creator in item.creators:
            role = creator.role if creator.role in info.creators else info.creators[0]
            creators.append(
                Creator(
                    role=role,
                    family=creator.family,
                    given=creator.given,
                    pid=creator.pid if target.identifiers else None,
                )
            )
    elif item.creators:
        lost.append("creators")
    return ItemChange(type=item.type, fields=fields, pids=pids, creators=creators, tags=item.tags), sorted(lost)
