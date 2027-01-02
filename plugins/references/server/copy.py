"""Reads and writes the tables of one library. Knows nothing about users, versions of others, and what is allowed."""

import json
import sqlite3
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from itertools import batched

from bibliograph.plugin_api import (
    Changes,
    Contribution,
    Creator,
    Entity,
    EntityKind,
    Folder,
    Item,
    ItemContent,
    ItemPage,
    ItemQuery,
    ItemRow,
    Qualifier,
    RemotePerson,
    Schema,
    Search,
    ShownCreator,
    SortKey,
    Statement,
    note_text,
    sort_text,
)

from .conditions import condition
from .names import inverted, year_of

SHOWN_CREATORS = 3
CREATOR = ":"
"""Begins the place of a creator in `references_links`, before the position"""


def _entity(column: str, place: str) -> str:
    """The name of a place in an item, from the first of its identifiers whose name is known, see `references_links`."""
    return f"(SELECT entities.{column} FROM references_links JOIN references_entities entities USING (pid) WHERE item = items.key AND place = {place} ORDER BY number LIMIT 1)"


# Text by which each column is sorted. Identifiers are replaced by names here too
_ORDER = {
    SortKey.TITLE: "items.title_sort",
    SortKey.YEAR: "items.year",
    SortKey.TYPE: "items.type",
    SortKey.MODIFIED: "items.modified",
    SortKey.PUBLICATION: f"COALESCE({_entity('sort', 'items.publication_field')}, items.publication_sort)",
    SortKey.CREATORS: f"COALESCE({_entity('sort', "':0'")}, first.sort, '')",
}

_LIST = "(SELECT value FROM json_each(?))"

_PIDS = "(SELECT item, pid FROM references_links UNION ALL SELECT item, object FROM references_statements WHERE kind = 'iri')"
"""Everything that can have a name in an authority file"""


@dataclass(frozen=True)
class Stored[T]:
    """An object with the version that the other system has given it."""

    current: T
    remote_version: int


@dataclass(frozen=True)
class FileRecord:
    """What is known about the file of an attachment."""

    name: str
    media_type: str
    md5: str
    mtime: int
    """Milliseconds"""


@dataclass
class _Link:
    """What a name stands for."""

    pids: list[str] = dataclass_field(default_factory=list)
    name: str | None = None
    """The first one that is known"""


class Copy:
    """The tables of a library, within one transaction."""

    def __init__(self, connection: sqlite3.Connection, schema: Schema):
        self._connection = connection
        self._schema = schema

    # Versions

    def version(self) -> int:
        """Number of the last change."""
        return int(self._connection.execute("SELECT version FROM references_state").fetchone()[0])

    def next_version(self) -> int:
        """Count a change."""
        self._connection.execute("UPDATE references_state SET version = version + 1")
        return self.version()

    def remote_version(self) -> int:
        """Up to where the changes of the other system are known."""
        return int(self._connection.execute("SELECT remote_version FROM references_state").fetchone()[0])

    def set_remote_version(self, version: int) -> None:
        """Remember up to where the changes of the other system are known."""
        self._connection.execute("UPDATE references_state SET remote_version = ?", (version,))

    def changes(self, since: int) -> Changes:
        """What has a higher version."""

        def keys(sql: str, *values: str) -> list[str]:
            return [row[0] for row in self._connection.execute(sql, (since, *values))]

        deleted = "SELECT key FROM references_deleted WHERE version > ? AND kind = ? ORDER BY key"
        return Changes(
            version=self.version(),
            items=keys("SELECT key FROM references_items WHERE version > ? ORDER BY key"),
            folders=keys("SELECT key FROM references_folders WHERE version > ? ORDER BY key"),
            deleted_items=keys(deleted, "item"),
            deleted_folders=keys(deleted, "folder"),
        )

    # Items

    def find(
        self, query: ItemQuery, search: Search | None, pids: Sequence[str], among: Collection[str] | None
    ) -> ItemPage:
        """Search and sort items.

        Args:
            query: What is wanted
            search: Translation of the text in the query
            pids: The identifiers in the query, and equivalent ones
            among: The keys of the items in the `ItemSet` of the query, or None
        """
        where, values = self._where(query, search, pids, among)
        total = self._connection.execute(f"SELECT COUNT(*) FROM references_items items WHERE {where}", values)
        rows = self._connection.execute(
            f"""
            SELECT items.key, items.version, items.type, items.title, items.year, items.modified,
                COALESCE({_entity("name", "items.publication_field")}, items.publication) AS publication
            {self._sorted(query, where)}
            LIMIT :limit OFFSET :offset
            """,
            values,
        ).fetchall()
        creators = self._creators([row["key"] for row in rows])
        return ItemPage(
            total=total.fetchone()[0],
            items=[ItemRow(**row, creators=_summary(creators.get(row["key"], []))) for row in rows],
        )

    def find_keys(
        self, query: ItemQuery, search: Search | None, pids: Sequence[str], among: Collection[str] | None
    ) -> list[str]:
        """The keys of all items that `find` returns page by page."""
        where, values = self._where(query, search, pids, among)
        return [
            row["key"] for row in self._connection.execute(f"SELECT items.key {self._sorted(query, where)}", values)
        ]

    def count_by_folder(self, without: Collection[str]) -> dict[str, int]:
        """How many items `find` returns for each folder, without those that are empty.

        Args:
            without: Types of items that do not count
        """
        rows = self._connection.execute(
            """
            SELECT folder, count(*) AS number
            FROM references_folder_items JOIN references_items items ON items.key = item
            WHERE items.parent IS NULL AND NOT items.trashed
                AND items.type NOT IN (SELECT value FROM json_each(?))
            GROUP BY folder
            """,
            (json.dumps(list(without)),),
        )
        return {row["folder"]: row["number"] for row in rows}

    @staticmethod
    def _where(
        query: ItemQuery, search: Search | None, pids: Sequence[str], among: Collection[str] | None
    ) -> tuple[str, dict[str, str | int | None]]:
        """The condition for a query, with its values."""
        conditions = ["items.parent IS :parent", "items.trashed = :trashed"]
        values: dict[str, str | int | None] = query.model_dump(mode="json", exclude={"pids", "among"})
        if query.folder is not None:
            conditions.append("items.key IN (SELECT item FROM references_folder_items WHERE folder = :folder)")
        if query.pids:
            conditions.append(
                "items.key IN (SELECT item FROM references_links WHERE pid IN (SELECT value FROM json_each(:pids)))"
            )
            values["pids"] = json.dumps(list(pids))
        if among is not None:
            conditions.append("items.key IN (SELECT value FROM json_each(:among))")
            values["among"] = json.dumps(list(among))
        if search is not None:
            conditions.append(condition(search, values))
        return " AND ".join(conditions), values

    @staticmethod
    def _sorted(query: ItemQuery, where: str) -> str:
        """The part of a statement that finds and sorts the items."""
        direction = "DESC" if query.descending else "ASC"
        order = [f"{_ORDER[query.sort]} {direction}"]
        order += [_ORDER[key] for key in (SortKey.CREATORS, SortKey.YEAR, SortKey.TITLE) if key is not query.sort]
        return f"""
            FROM references_items items
            LEFT JOIN references_creators first ON first.item = items.key AND first.position = 0
            WHERE {where}
            ORDER BY {", ".join(order)}, items.key
        """

    def items(self, keys: Sequence[str]) -> dict[str, Stored[Item]]:
        """Items by their keys. Those that do not exist are missing."""
        wanted = (json.dumps(list(keys)),)  # One parameter, because SQLite limits their number
        rows = self._connection.execute(f"SELECT * FROM references_items WHERE key IN {_LIST}", wanted).fetchall()
        creators = self._creators(keys)
        folders: dict[str, list[str]] = {}
        for row in self._connection.execute(
            f"SELECT item, folder FROM references_folder_items WHERE item IN {_LIST} ORDER BY folder", wanted
        ):
            folders.setdefault(row["item"], []).append(row["folder"])
        links = self._links(keys)
        statements = self._statements(keys)
        result = {}
        for row in rows:
            key = row["key"]
            fields: dict[str, str] = json.loads(row["fields"])
            linked = {place: link for place, link in links.get(key, {}).items() if not place.startswith(CREATOR)}
            item = Item(
                key=key,
                version=row["version"],
                type=row["type"],
                parent=row["parent"],
                fields=fields,
                pids={field: link.pids for field, link in linked.items()},
                names={field: link.name or fields.get(field, "") for field, link in linked.items()},
                creators=creators.get(key, []),
                tags=json.loads(row["tags"]),
                folders=folders.get(key, []),
                statements=statements.get(key, []),
                trashed=bool(row["trashed"]),
                created=row["created"],
                modified=row["modified"],
            )
            result[key] = Stored(item, row["remote_version"])
        return result

    def put_item(
        self, key: str, content: ItemContent, version: int, remote_version: int, created: str, modified: str
    ) -> None:
        """Create or replace an item."""
        title = self._schema.field_for(content.type, "title")
        date = self._schema.field_for(content.type, "date")
        publication = self._schema.field_for(content.type, "publicationTitle")
        shown_title = content.fields.get(title or "", "")
        shown_publication = content.fields.get(publication or "", "")
        values = {
            "key": key,
            "version": version,
            "remote_version": remote_version,
            "type": content.type,
            "parent": content.parent,
            "fields": json.dumps(content.fields, ensure_ascii=False),
            "tags": json.dumps(content.tags, ensure_ascii=False),
            "created": created,
            "modified": modified,
            "title": shown_title,
            "title_sort": sort_text(shown_title),
            "year": year_of(content.fields.get(date or "", "")),
            "publication": shown_publication,
            "publication_sort": sort_text(shown_publication),
            "publication_field": publication,
            "trashed": content.trashed,
        }
        columns = ", ".join(values)
        updates = ", ".join(f"{name} = excluded.{name}" for name in values if name != "key")
        self._connection.execute(
            f"INSERT INTO references_items ({columns}) VALUES ({', '.join(f':{name}' for name in values)}) ON CONFLICT (key) DO UPDATE SET {updates}",
            values,
        )
        for table in ("creators", "links", "folder_items", "statements"):
            self._connection.execute(f"DELETE FROM references_{table} WHERE item = ?", (key,))
        self._connection.executemany(
            "INSERT INTO references_creators VALUES (?, ?, ?, ?, ?, ?)",
            [
                (key, position, each.role, each.family, each.given, sort_text(inverted(each)))
                for position, each in enumerate(content.creators)
            ],
        )
        self._connection.executemany(
            "INSERT INTO references_links VALUES (?, ?, ?, ?)",
            [(key, place, number, pid) for place, pids in _places(content) for number, pid in enumerate(pids)],
        )
        self._connection.executemany(
            "INSERT INTO references_folder_items VALUES (?, ?)", [(folder, key) for folder in content.folders]
        )
        self._put_statements(key, content.statements)
        self._connection.execute("DELETE FROM references_deleted WHERE kind = 'item' AND key = ?", (key,))
        self._index({key: content})

    def file(self, key: str) -> FileRecord | None:
        """The file of an attachment."""
        row = self._connection.execute(
            "SELECT name, media_type, md5, mtime FROM references_files WHERE item = ?", (key,)
        ).fetchone()
        return FileRecord(**row) if row else None

    def put_file(self, key: str, file: FileRecord) -> None:
        """Note the file of an attachment, which has to exist."""
        self._connection.execute(
            "INSERT OR REPLACE INTO references_files (item, name, media_type, md5, mtime) VALUES (?, ?, ?, ?, ?)",
            (key, file.name, file.media_type, file.md5, file.mtime),
        )

    def contributions(self, keys: Sequence[str]) -> dict[str, list[Contribution]]:
        """Who has created and changed items, see `LibraryContent.contributions`."""
        found: dict[str, list[Contribution]] = {}
        for row in self._connection.execute(
            f"SELECT * FROM references_people WHERE item IN {_LIST} ORDER BY item, action, time DESC, person",
            (json.dumps(list(keys)),),
        ):
            found.setdefault(row["item"], []).append(
                Contribution(row["person"], row["action"], row["time"], row["name"], row["address"])
            )
        return found

    def put_contribution(self, key: str, contribution: Contribution) -> None:
        """Note who has created or changed an item. This replaces the creator, or an earlier change of the same person."""
        self._connection.execute(
            "INSERT OR REPLACE INTO references_people (item, action, person, time) VALUES (?, ?, ?, ?)",
            (key, contribution.action, contribution.person, contribution.time),
        )

    def add_contribution(self, key: str, contribution: Contribution) -> None:
        """Note what another system says, unless it is known already who has created the item, or a later change."""
        conflict = "WHERE false" if contribution.action == "created" else "WHERE excluded.time > time"
        self._connection.execute(
            f"INSERT INTO references_people (item, action, person, time, name, address) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT DO UPDATE SET time = excluded.time {conflict}",
            (
                key,
                contribution.action,
                contribution.person,
                contribution.time,
                contribution.name,
                contribution.address,
            ),
        )

    def rename_people(self, people: Iterable[RemotePerson]) -> None:
        """Use the present names and addresses of people in another system for all items."""
        self._connection.executemany(
            "UPDATE references_people SET name = :name, address = :address WHERE person = :id AND (name <> :name OR address <> :address)",
            [person.model_dump() for person in people],
        )

    def forget_people(self) -> None:
        """Delete who has created and changed items."""
        self._connection.execute("DELETE FROM references_people")

    def children(self, keys: Sequence[str]) -> list[str]:
        """The keys of the notes and attachments of items, the oldest first."""
        return [
            row["key"]
            for row in self._connection.execute(
                f"SELECT key FROM references_items WHERE parent IN {_LIST} AND NOT trashed ORDER BY created, rowid",
                (json.dumps(list(keys)),),
            )
        ]

    def referring(self, objects: Sequence[str]) -> list[str]:
        """The keys of the items with a statement that has one of these objects, the oldest first."""
        return [
            row["key"]
            for row in self._connection.execute(
                f"SELECT key FROM references_items WHERE key IN (SELECT item FROM references_statements WHERE object IN {_LIST} AND kind != 'text') AND NOT trashed ORDER BY created, rowid",
                (json.dumps(list(objects)),),
            )
        ]

    def count_from(self, before: "Copy") -> None:
        """Mark everything as changed after the last change of `before`, whose place this content takes.

        Versions never go back. Otherwise clients would take old objects for the present ones.
        """
        version = before.version() + 1
        self._connection.execute("UPDATE references_state SET version = ?", (version,))
        for kind, table in (("item", "references_items"), ("folder", "references_folders")):
            self._connection.execute(f"UPDATE {table} SET version = ?", (version,))
            gone = "SELECT key FROM references_deleted WHERE kind = ?"
            known = {row[0] for row in before._connection.execute(f"SELECT key FROM {table} UNION {gone}", (kind,))}
            known |= {row[0] for row in self._connection.execute(gone, (kind,))}
            known -= {row[0] for row in self._connection.execute(f"SELECT key FROM {table}")}
            self._connection.executemany(
                "INSERT OR REPLACE INTO references_deleted VALUES (?, ?, ?)", [(kind, key, version) for key in known]
            )

    def delete_item(self, key: str, version: int) -> list[str]:
        """Delete an item with its children, and return the keys of all that are gone."""
        return self._delete("item", key, version)

    # Folders

    def folders(self) -> list[Stored[Folder]]:
        """All folders, sorted by name."""
        rows = self._connection.execute("SELECT * FROM references_folders").fetchall()
        rows.sort(key=lambda row: (sort_text(row["name"]), row["key"]))
        return [
            Stored(Folder(**{name: row[name] for name in Folder.model_fields}), row["remote_version"]) for row in rows
        ]

    def put_folder(self, folder: Folder, remote_version: int) -> None:
        """Create or replace a folder."""
        self._connection.execute(
            "INSERT INTO references_folders VALUES (?, ?, ?, ?, ?) ON CONFLICT (key) DO UPDATE SET version = excluded.version, remote_version = excluded.remote_version, name = excluded.name, parent = excluded.parent",
            (folder.key, folder.version, remote_version, folder.name, folder.parent),
        )
        self._connection.execute("DELETE FROM references_deleted WHERE kind = 'folder' AND key = ?", (folder.key,))

    def delete_folder(self, key: str, version: int) -> list[str]:
        """Delete a folder with those in it, and return the keys of all that are gone."""
        return self._delete("folder", key, version)

    # Entities

    def entities(self, kind: EntityKind | None) -> list[Entity]:
        """What the library itself knows about names, sorted by name."""
        rows = self._connection.execute(
            "SELECT pid, kind, name, note FROM references_entities WHERE own AND (:kind IS NULL OR kind = :kind) ORDER BY sort, note, pid",
            {"kind": kind},
        )
        return [Entity(**row) for row in rows]

    def put_entity(self, entity: Entity) -> None:
        """Add or replace an entity."""
        self._connection.execute(
            "INSERT OR REPLACE INTO references_entities (pid, kind, name, note, sort, own) VALUES (?, ?, ?, ?, ?, 1)",
            (entity.pid, entity.kind, entity.name, entity.note, sort_text(entity.name)),
        )
        self._index_name(entity.pid)

    def put_name(self, entity: Entity) -> bool:
        """Keep a name from an authority file, unless the library has its own. Returns whether something has changed."""
        old = self._connection.execute(
            "SELECT name, own FROM references_entities WHERE pid = ?", (entity.pid,)
        ).fetchone()
        if old and (old["own"] or old["name"] == entity.name):
            return False
        self._connection.execute(
            "INSERT OR REPLACE INTO references_entities (pid, kind, name, note, sort, own) VALUES (?, ?, ?, ?, ?, 0)",
            (entity.pid, entity.kind, entity.name, entity.note, sort_text(entity.name)),
        )
        self._index_name(entity.pid)
        return True

    def pids(self, among: Sequence[str]) -> list[str]:
        """Identifiers that occur in items.

        Args:
            among: Only these. If it is empty, all for which there is no name
        """
        condition = f"pid IN {_LIST}" if among else "pid NOT IN (SELECT pid FROM references_entities)"
        wanted = (json.dumps(list(among)),) if among else ()
        rows = self._connection.execute(f"SELECT DISTINCT pid FROM {_PIDS} WHERE {condition}", wanted)
        return [row["pid"] for row in rows]

    def pids_of(self, keys: Sequence[str]) -> list[str]:
        """Identifiers in these items for which there is no name."""
        rows = self._connection.execute(
            f"SELECT DISTINCT pid FROM {_PIDS} WHERE item IN {_LIST} AND pid NOT IN (SELECT pid FROM references_entities)",
            (json.dumps(list(keys)),),
        )
        return [row["pid"] for row in rows]

    def delete_entity(self, pid: str) -> bool:
        """Delete an entity of the library and return whether there was one."""
        found = self._connection.execute("DELETE FROM references_entities WHERE pid = ? AND own", (pid,)).rowcount > 0
        self._index_name(pid)
        return found

    # Search index

    def index_missing(self) -> None:
        """Fill the index for items that were stored before there was one."""
        keys = [
            row["key"]
            for row in self._connection.execute(
                "SELECT key FROM references_items WHERE key NOT IN (SELECT item FROM references_texts)"
            )
        ]
        for batch in batched(keys, 500, strict=False):
            self._index({key: stored.current for key, stored in self.items(batch).items()})

    def _index_name(self, pid: str) -> None:
        """Renew the index of all items with an identifier whose name has changed."""
        rows = self._connection.execute(
            "SELECT DISTINCT item FROM references_links WHERE pid = ?",
            (pid,),
        ).fetchall()
        for batch in batched([row["item"] for row in rows], 500, strict=False):
            self._index({key: stored.current for key, stored in self.items(batch).items()})

    def _index(self, items: Mapping[str, ItemContent]) -> None:
        """Replace the texts of items in the index."""
        self._remove_texts(list(items))
        pids = {pid for content in items.values() for _, own in _places(content) for pid in own}
        names: dict[str, str] = dict(
            self._connection.execute(
                f"SELECT pid, name FROM references_entities WHERE pid IN {_LIST}", (json.dumps(list(pids)),)
            ).fetchall()
            if pids
            else ()
        )
        first = self._connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM references_texts").fetchone()[0]
        texts = [(key, place, text) for key, content in items.items() for place, text in _texts(content, names)]
        self._connection.executemany(
            "INSERT INTO references_texts VALUES (?, ?, ?)",
            [(number, key, place) for number, (key, place, _) in enumerate(texts, first)],
        )
        self._connection.executemany(
            "INSERT INTO references_search (rowid, text) VALUES (?, ?)",
            [(number, sort_text(text)) for number, (_, _, text) in enumerate(texts, first)],
        )

    def _remove_texts(self, keys: Sequence[str]) -> None:
        wanted = (json.dumps(list(keys)),)
        self._connection.execute(
            f"DELETE FROM references_search WHERE rowid IN (SELECT id FROM references_texts WHERE item IN {_LIST})",
            wanted,
        )
        self._connection.execute(f"DELETE FROM references_texts WHERE item IN {_LIST}", wanted)

    # Helpers

    def _creators(self, keys: Sequence[str]) -> dict[str, list[ShownCreator]]:
        links = self._links(keys)
        creators: dict[str, list[ShownCreator]] = {}
        for row in self._connection.execute(
            f"SELECT item, position, role, family, given FROM references_creators WHERE item IN {_LIST} ORDER BY item, position",
            (json.dumps(list(keys)),),
        ):
            link = links.get(row["item"], {}).get(f"{CREATOR}{row['position']}", _Link())
            creator = Creator(role=row["role"], family=row["family"], given=row["given"], pids=link.pids)
            shown = ShownCreator(**creator.model_dump(), name=link.name or inverted(creator))
            creators.setdefault(row["item"], []).append(shown)
        return creators

    def _links(self, keys: Sequence[str]) -> dict[str, dict[str, _Link]]:
        """The identifiers of names, by the keys of the items and the places."""
        links: dict[str, dict[str, _Link]] = {}
        for row in self._connection.execute(
            f"SELECT item, place, pid, name FROM references_links LEFT JOIN references_entities USING (pid) WHERE item IN {_LIST} ORDER BY item, place, number",
            (json.dumps(list(keys)),),
        ):
            link = links.setdefault(row["item"], {}).setdefault(row["place"], _Link())
            link.pids.append(row["pid"])
            link.name = link.name or row["name"]
        return links

    def _statements(self, keys: Sequence[str]) -> dict[str, list[Statement]]:
        wanted = (json.dumps(list(keys)),)
        qualifiers: dict[tuple[str, int], list[Qualifier]] = {}
        for row in self._connection.execute(
            f"SELECT * FROM references_qualifiers WHERE item IN {_LIST} ORDER BY item, number, position", wanted
        ):
            qualifiers.setdefault((row["item"], row["number"]), []).append(
                Qualifier.model_validate(_values(row, Qualifier))
            )
        statements: dict[str, list[Statement]] = {}
        for row in self._connection.execute(
            f"SELECT * FROM references_statements WHERE item IN {_LIST} ORDER BY item, number", wanted
        ):
            own = qualifiers.get((row["item"], row["number"]), [])
            statements.setdefault(row["item"], []).append(
                Statement.model_validate({**_values(row, Statement), "qualifiers": own})
            )
        return statements

    def _put_statements(self, key: str, statements: Sequence[Statement]) -> None:
        def values(entry: Qualifier) -> tuple[str, ...]:
            return (entry.predicate, entry.kind, entry.object, entry.datatype, entry.language)

        self._connection.executemany(
            "INSERT INTO references_statements VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(key, number, each.id, each.subject, *values(each)) for number, each in enumerate(statements)],
        )
        self._connection.executemany(
            "INSERT INTO references_qualifiers VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (key, number, position, *values(qualifier))
                for number, each in enumerate(statements)
                for position, qualifier in enumerate(each.qualifiers)
            ],
        )

    def _delete(self, kind: str, key: str, version: int) -> list[str]:
        table = f"references_{kind}s"
        rows = self._connection.execute(
            f"WITH RECURSIVE gone (key) AS (SELECT key FROM {table} WHERE key = ? UNION SELECT child.key FROM {table} child JOIN gone ON child.parent = gone.key) SELECT key FROM gone",
            (key,),
        ).fetchall()
        keys = [row["key"] for row in rows]
        if kind == "item":
            self._remove_texts(keys)
        self._connection.execute(f"DELETE FROM {table} WHERE key = ?", (key,))
        self._connection.executemany(
            "INSERT OR REPLACE INTO references_deleted VALUES (?, ?, ?)", [(kind, gone, version) for gone in keys]
        )
        return keys


def _values(row: sqlite3.Row, model: type[Qualifier]) -> dict[str, str]:
    """What a row has for a model."""
    return {name: row[name] for name in model.model_fields if name != "qualifiers"}


def _places(content: ItemContent) -> Iterator[tuple[str, list[str]]]:
    """The places of an item that can have identifiers, as in `references_links`, with these identifiers."""
    yield from content.pids.items()
    yield from ((f"{CREATOR}{position}", creator.pids) for position, creator in enumerate(content.creators))


def _texts(content: ItemContent, names: Mapping[str, str]) -> Iterator[tuple[str, str]]:
    """What can be found of an item, with the place of each text. Names of entities come in addition to printed names."""
    for field, text in content.fields.items():
        yield f"field:{field}", note_text(text) if field == "note" else text
        for name in _names_of(content.pids.get(field, []), names, text):
            yield f"field:{field}", name
    for creator in content.creators:
        # The name in both orders
        yield f"role:{creator.role}", f"{creator.family}, {creator.given or ''} {creator.family}"
        for name in _names_of(creator.pids, names, inverted(creator)):
            yield f"role:{creator.role}", name
    for tag in content.tags:
        yield "tags", tag


def _names_of(pids: Sequence[str], names: Mapping[str, str], printed: str) -> list[str]:
    """The names that are known for identifiers, without repetitions and the printed one."""
    return [name for name in dict.fromkeys(names.get(pid, "") for pid in pids) if name and name != printed]


def _summary(creators: Iterable[ShownCreator]) -> str:
    """The creators with the role of the first one."""
    everybody = list(creators)
    names = [creator.name for creator in everybody if creator.role == everybody[0].role]
    return "; ".join(names[:SHOWN_CREATORS]) + (" et al." if len(names) > SHOWN_CREATORS else "")
