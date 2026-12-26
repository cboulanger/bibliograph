"""Tables in CSV format, for spreadsheets.

The first line has the names of the fields, `type`, `tags`, `note` and the roles of persons. Persons and tags are separated by
semicolons.
"""

import csv
import io
from collections.abc import Iterable, Mapping, Sequence

from bibliograph.plugin_api import Creator, FileContent, FileFormat, InvalidRequest, Item, ItemChange, Schema
from pydantic import ValidationError

from .notes import NOTE, join, with_note

SEPARATOR = "; "
FORMULA = ("=", "+", "-", "@", "\t")
"""A spreadsheet runs cells that start with one of these"""


class Table(FileFormat):
    """See the description of the module."""

    id = "csv"
    label = "CSV"
    extensions = (".csv", ".tsv")
    media_type = "text/csv"

    def recognizes(self, text: str) -> bool:
        """Whether the first line looks like the names of columns."""
        first = text.lstrip("\ufeff").partition("\n")[0]
        return "title" in first.lower() and any(mark in first for mark in ",;\t")

    def read(self, text: str, schema: Schema) -> FileContent:
        """Read all lines."""
        text = text.lstrip("\ufeff")
        first = text.partition("\n")[0]
        delimiter = max(",;\t", key=first.count)
        # A cell can contain a long abstract
        csv.field_size_limit(max(csv.field_size_limit(), 1_000_000))
        rows = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
        try:
            header = next(rows, [])
            columns, unknown = _columns(header, schema)
            if not columns:
                raise InvalidRequest("The first line has to contain names of fields, such as 'title'")
            problems = [f"The column '{name}' is unknown" for name in unknown]
            items = []
            for row in rows:
                cells = {name: _plain(cell) for name, cell in zip(columns, row, strict=False) if name and cell.strip()}
                if cells:
                    try:
                        note = cells.pop(NOTE, "")
                        items += with_note(_read_item(cells, schema, problems, rows.line_num), note, schema)
                    except ValidationError as error:
                        problems.append(f"Line {rows.line_num}: {error.errors()[0]['msg']}")
        except csv.Error as error:
            raise InvalidRequest(f"This is no table: {error}") from error
        return FileContent(items=items, problems=problems)

    def write(self, items: Sequence[Item], schema: Schema, notes: Mapping[str, Sequence[str]], library: str) -> str:
        """Write all items, with a column for everything that at least one of them has."""
        roles = _in_order((role for info in schema.types.values() for role in info.creators), _roles(items))
        fields = _in_order((name for info in schema.types.values() for name in info.fields), _fields(items))
        output = io.StringIO()
        writer = csv.writer(output)
        last = [NOTE] if notes else []
        writer.writerow(["type", *roles, *fields, "tags", *last])
        for item in items:
            persons = [
                SEPARATOR.join(_write_name(creator) for creator in item.creators if creator.role == role)
                for role in roles
            ]
            cells = [item.type, *persons, *(item.fields.get(field, "") for field in fields), SEPARATOR.join(item.tags)]
            if notes:
                cells.append(join(notes.get(item.key, ())))
            writer.writerow([_safe(cell) for cell in cells])
        # The mark at the beginning tells Excel that this is UTF-8
        return f"\ufeff{output.getvalue()}"


def _columns(header: Iterable[str], schema: Schema) -> tuple[list[str], list[str]]:
    """What each column contains, an empty text for unknown ones, and the names of these."""
    known = ["type", "tags", *(role for info in schema.types.values() for role in info.creators), *schema.fields]
    names = {name.casefold(): name for name in reversed(known)}
    for labels in schema.labels.values():
        for by_name in (labels.fields, labels.creators):
            for name, label in by_name.items():
                names.setdefault(label.casefold(), name)
    cells = [cell.strip() for cell in header]
    columns = [names.get(cell.casefold(), "") for cell in cells]
    if not any(columns):
        return [], cells
    return columns, [cell for cell, column in zip(cells, columns, strict=True) if cell and not column]


def _read_item(cells: dict[str, str], schema: Schema, problems: list[str], line: int) -> ItemChange:
    by_label = {label.casefold(): name for labels in schema.labels.values() for name, label in labels.types.items()}
    wanted = cells.pop("type", "") or "book"
    item_type = wanted if wanted in schema.types else by_label.get(wanted.casefold(), "")
    if item_type not in schema.types:
        item_type = "document" if "document" in schema.types else next(iter(schema.types))
        problems.append(f"Line {line}: there is no type '{wanted}'")
    info = schema.types[item_type]
    tags = [tag.strip() for tag in cells.pop("tags", "").split(";") if tag.strip()]
    creators = []
    fields: dict[str, str] = {}
    lost = []
    for name, text in cells.items():
        if name in schema.fields:
            described = schema.fields[name]
            field = name if name in info.fields else schema.field_for(item_type, described.base or name)
            if field and field not in fields:
                fields[field] = text
            else:
                lost.append(name)
        elif name in info.creators:
            creators += [_read_name(name, person) for person in text.split(";") if person.strip()]
        else:
            lost.append(name)
    if lost:
        problems.append(f"Line {line}: the type '{item_type}' has no {', '.join(lost)}")
    return ItemChange(type=item_type, fields=fields, creators=creators, tags=tags)


def _read_name(role: str, text: str) -> Creator:
    family, _, given = (part.strip() for part in text.partition(","))
    return Creator(role=role, family=family or given, given=(given or None) if family else None)


def _write_name(creator: Creator) -> str:
    return f"{creator.family}, {creator.given}" if creator.given else creator.family


def _roles(items: Sequence[Item]) -> set[str]:
    return {creator.role for item in items for creator in item.creators}


def _fields(items: Sequence[Item]) -> set[str]:
    return {name for item in items for name in item.fields}


def _in_order(order: Iterable[str], used: set[str]) -> list[str]:
    """The names that are used, in the order of the schema, and then those that it does not know."""
    known = [name for name in dict.fromkeys(order) if name in used]
    return known + sorted(used - set(known))


def _safe(cell: str) -> str:
    return f"'{cell}" if cell.startswith(FORMULA) else cell


def _plain(cell: str) -> str:
    cell = cell.strip()
    return cell[1:] if cell.startswith("'") and cell[1:].startswith(FORMULA) else cell
