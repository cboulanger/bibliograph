"""Reads and writes the tables of one library. Knows nothing about users, versions of others, and what is allowed."""

import json
import sqlite3
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import batched

from bibliograph.plugin_api import (
    Changes,
    Creator,
    Entity,
    EntityKind,
    Folder,
    Item,
    ItemContent,
    ItemPage,
    ItemQuery,
    ItemRow,
    Schema,
    Search,
    ShownCreator,
    SortKey,
    note_text,
    sort_text,
)

from .conditions import condition
from .names import inverted, year_of

SHOWN_CREATORS = 3

# Text by which each column is sorted. Identifiers are replaced by names here too
_ORDER = {
    SortKey.TITLE: "items.title_sort",
    SortKey.YEAR: "items.year",
    SortKey.TYPE: "items.type",
    SortKey.MODIFIED: "items.modified",
    SortKey.PUBLICATION: "COALESCE(publications.sort, items.publication_sort)",
    SortKey.CREATORS: "COALESCE(first_entity.sort, first.sort, '')",
}

_LIST = "(SELECT value FROM json_each(?))"


@dataclass(frozen=True)
class Stored[T]:
    """An object with the version that the other system has given it."""

    current: T
    remote_version: int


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

    def find(self, query: ItemQuery, search: Search | None, pids: Sequence[str]) -> ItemPage:
        """Search and sort items.

        Args:
            query: What is wanted
            search: Translation of the text in the query
            pids: The identifier in the query, and equivalent ones
        """
        where, values = self._where(query, search, pids)
        total = self._connection.execute(f"SELECT COUNT(*) FROM references_items items WHERE {where}", values)
        rows = self._connection.execute(
            f"""
            SELECT items.key, items.version, items.type, items.title, items.year, items.modified,
                COALESCE(publications.name, items.publication) AS publication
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

    def find_keys(self, query: ItemQuery, search: Search | None, pids: Sequence[str]) -> list[str]:
        """The keys of all items that `find` returns page by page."""
        where, values = self._where(query, search, pids)
        return [
            row["key"] for row in self._connection.execute(f"SELECT items.key {self._sorted(query, where)}", values)
        ]

    def count_by_folder(self) -> dict[str, int]:
        """How many items `find` returns for each folder, without those that are empty."""
        rows = self._connection.execute(
            """
            SELECT folder, count(*) AS number
            FROM references_folder_items JOIN references_items items ON items.key = item
            WHERE items.parent IS NULL AND NOT items.trashed
            GROUP BY folder
            """
        )
        return {row["folder"]: row["number"] for row in rows}

    @staticmethod
    def _where(query: ItemQuery, search: Search | None, pids: Sequence[str]) -> tuple[str, dict[str, str | int | None]]:
        """The condition for a query, with its values."""
        conditions = ["items.parent IS :parent", "items.trashed = :trashed"]
        values: dict[str, str | int | None] = query.model_dump(mode="json")
        if query.folder is not None:
            conditions.append("items.key IN (SELECT item FROM references_folder_items WHERE folder = :folder)")
        if query.pid is not None:
            conditions.append(
                "items.key IN (SELECT item FROM references_creators WHERE pid IN (SELECT value FROM json_each(:pids)) UNION SELECT item FROM references_pids WHERE pid IN (SELECT value FROM json_each(:pids)))"
            )
            values["pids"] = json.dumps(pids or [query.pid])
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
            LEFT JOIN references_entities first_entity ON first_entity.pid = first.pid
            LEFT JOIN references_pids links ON links.item = items.key AND links.field = items.publication_field
            LEFT JOIN references_entities publications ON publications.pid = links.pid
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
        pids: dict[str, dict[str, str]] = {}
        names: dict[str, dict[str, str]] = {}
        for row in self._connection.execute(
            f"SELECT item, field, pid, name FROM references_pids LEFT JOIN references_entities USING (pid) WHERE item IN {_LIST}",
            wanted,
        ):
            pids.setdefault(row["item"], {})[row["field"]] = row["pid"]
            if row["name"] is not None:
                names.setdefault(row["item"], {})[row["field"]] = row["name"]
        result = {}
        for row in rows:
            key = row["key"]
            fields: dict[str, str] = json.loads(row["fields"])
            own_pids = pids.get(key, {})
            item = Item(
                key=key,
                version=row["version"],
                type=row["type"],
                parent=row["parent"],
                fields=fields,
                pids=own_pids,
                names={field: names.get(key, {}).get(field) or fields.get(field, "") for field in own_pids},
                creators=creators.get(key, []),
                tags=json.loads(row["tags"]),
                folders=folders.get(key, []),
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
        for table in ("creators", "pids", "folder_items"):
            self._connection.execute(f"DELETE FROM references_{table} WHERE item = ?", (key,))
        self._connection.executemany(
            "INSERT INTO references_creators VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (key, position, each.role, each.family, each.given, each.pid, sort_text(inverted(each)))
                for position, each in enumerate(content.creators)
            ],
        )
        self._connection.executemany(
            "INSERT INTO references_pids VALUES (?, ?, ?)", [(key, field, pid) for field, pid in content.pids.items()]
        )
        self._connection.executemany(
            "INSERT INTO references_folder_items VALUES (?, ?)", [(folder, key) for folder in content.folders]
        )
        self._connection.execute("DELETE FROM references_deleted WHERE kind = 'item' AND key = ?", (key,))
        self._index({key: content})

    def children(self, keys: Sequence[str]) -> list[str]:
        """The keys of the notes and attachments of items, the oldest first."""
        return [
            row["key"]
            for row in self._connection.execute(
                f"SELECT key FROM references_items WHERE parent IN {_LIST} AND NOT trashed ORDER BY created, rowid",
                (json.dumps(list(keys)),),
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
        condition = (
            f"pid IN {_LIST}" if among else "pid IS NOT NULL AND pid NOT IN (SELECT pid FROM references_entities)"
        )
        wanted = (json.dumps(list(among)),) * 2 if among else ()
        rows = self._connection.execute(
            f"SELECT pid FROM references_creators WHERE {condition} UNION SELECT pid FROM references_pids WHERE {condition}",
            wanted,
        )
        return [row["pid"] for row in rows]

    def pids_of(self, keys: Sequence[str]) -> list[str]:
        """Identifiers in these items for which there is no name."""
        rows = self._connection.execute(
            f"SELECT pid FROM (SELECT pid FROM references_creators WHERE pid IS NOT NULL AND item IN {_LIST} UNION SELECT pid FROM references_pids WHERE item IN {_LIST}) WHERE pid NOT IN (SELECT pid FROM references_entities)",
            (json.dumps(list(keys)),) * 2,
        )
        return [row["pid"] for row in rows]

    def delete_entity(self, pid: str) -> bool:
        """Delete an entity of the library and return whether there was one."""
        found = self._connection.execute("DELETE FROM references_entities WHERE pid = ? AND own", (pid,)).rowcount > 0
        self._index_name(pid)
        return found

    # Search index

    def index_all(self) -> None:
        """Fill the index for items that were stored before there was one."""
        keys = [row["key"] for row in self._connection.execute("SELECT key FROM references_items")]
        for batch in batched(keys, 500, strict=False):
            self._index({key: stored.current for key, stored in self.items(batch).items()})

    def _index_name(self, pid: str) -> None:
        """Renew the index of all items with an identifier whose name has changed."""
        rows = self._connection.execute(
            "SELECT item FROM references_creators WHERE pid = :pid UNION SELECT item FROM references_pids WHERE pid = :pid",
            {"pid": pid},
        ).fetchall()
        for batch in batched([row["item"] for row in rows], 500, strict=False):
            self._index({key: stored.current for key, stored in self.items(batch).items()})

    def _index(self, items: Mapping[str, ItemContent]) -> None:
        """Replace the texts of items in the index."""
        self._remove_texts(list(items))
        pids = {pid for content in items.values() for pid in _pids(content)}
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
        creators: dict[str, list[ShownCreator]] = {}
        for row in self._connection.execute(
            f"SELECT item, role, family, given, pid, name FROM references_creators LEFT JOIN references_entities USING (pid) WHERE item IN {_LIST} ORDER BY item, position",
            (json.dumps(list(keys)),),
        ):
            creator = Creator(role=row["role"], family=row["family"], given=row["given"], pid=row["pid"])
            shown = ShownCreator(**creator.model_dump(), name=row["name"] or inverted(creator))
            creators.setdefault(row["item"], []).append(shown)
        return creators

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


def _pids(content: ItemContent) -> Iterator[str]:
    """All identifiers in an item."""
    yield from content.pids.values()
    yield from (creator.pid for creator in content.creators if creator.pid)


def _texts(content: ItemContent, names: Mapping[str, str]) -> Iterator[tuple[str, str]]:
    """What can be found of an item, with the place of each text. Names of entities come in addition to printed names."""
    for field, text in content.fields.items():
        yield f"field:{field}", note_text(text) if field == "note" else text
        name = names.get(content.pids.get(field, ""))
        if name and name != text:
            yield f"field:{field}", name
    for creator in content.creators:
        # The name in both orders
        yield f"role:{creator.role}", f"{creator.family}, {creator.given or ''} {creator.family}"
        name = names.get(creator.pid or "")
        if name and name != inverted(creator):
            yield f"role:{creator.role}", name
    for tag in content.tags:
        yield "tags", tag


def _summary(creators: Iterable[ShownCreator]) -> str:
    """The creators with the role of the first one."""
    everybody = list(creators)
    names = [creator.name for creator in everybody if creator.role == everybody[0].role]
    return "; ".join(names[:SHOWN_CREATORS]) + (" et al." if len(names) > SHOWN_CREATORS else "")
