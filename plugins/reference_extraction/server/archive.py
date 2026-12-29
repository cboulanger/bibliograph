"""The library "Cited references": publications that were found in PDFs, and which items cite them."""

import json
import threading
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from bibliograph.plugin_api import (
    Access,
    ClientEvent,
    Conflict,
    ExtractedReference,
    Item,
    ItemChange,
    LibraryContent,
    LibraryStore,
    NotFound,
    PluginContext,
    PublicationIndexes,
    ServiceUnavailable,
    Status,
    User,
    adapt,
    new_key,
    publication_of,
)
from reference_matching import Index

SETTING = "library"
LIBRARY_ID = "cited-references"
LIBRARY_NAME = "Cited references"
_LIST = "(SELECT value FROM json_each(?))"


class LibraryCreated(ClientEvent, name="reference_extraction.library_created"):
    """Administrators see one more library."""

    def visible_to(self, user: User, access: Access) -> bool:
        return user.is_admin


@dataclass(frozen=True)
class Citation:
    """An item of a library cites an entry."""

    id: int
    library: str
    item: str
    entry: str
    text: str
    places: list[str]
    service: str
    attachment: str
    found: str


@dataclass(frozen=True)
class Matches:
    """What is known about an entry and the items of one library."""

    same: list[str]
    different: list[str]


class Archive:
    """Keeps publications once, however many items cite them."""

    def __init__(self, context: PluginContext, indexes: PublicationIndexes):
        self._context = context
        self._indexes = indexes
        self.lock = threading.RLock()
        """For changes of entries together with what belongs to them"""

    # The library

    @property
    def library(self) -> str:
        """ID of the library, or an empty text if it was not needed yet."""
        library_id = self._context.settings.get(SETTING)
        if not isinstance(library_id, str):
            return ""
        try:
            return self._context.libraries.get(library_id).id
        except NotFound:
            return ""  # An administrator has deleted it

    def _content(self) -> LibraryContent:
        """The items of the library, which is created if it does not exist."""
        with self.lock:
            library = self.library or self._create()
        return self._context.service(LibraryStore).open(library, None)

    def _create(self) -> str:
        for number in range(1, 100):
            ending = "" if number == 1 else f"-{number}"
            try:
                library = self._context.libraries.add(
                    LIBRARY_ID + ending, LIBRARY_NAME + ending.replace("-", " "), admin_only=True
                )
            except Conflict:
                continue
            self._context.settings.set(SETTING, library.id)
            self._context.emit(LibraryCreated())
            return library.id
        raise ServiceUnavailable("The library for cited references cannot be created")

    # Reading

    def cited_by(self, library: str, item: str) -> list[Citation]:
        """What an item cites, in the order in which it was found."""
        return self._citations("library = ? AND item = ? ORDER BY id", (library, item))

    def citing(self, entries: Iterable[str]) -> list[Citation]:
        """Who cites one of these entries."""
        return self._citations(f"entry IN {_LIST} ORDER BY id", (json.dumps(list(entries)),))

    def _citations(self, condition: str, values: Sequence[str]) -> list[Citation]:
        if not (own := self.library):
            return []
        with self._context.libraries.open(own).read() as connection:
            rows = connection.execute(
                f"SELECT * FROM reference_extraction_citations WHERE {condition}", tuple(values)
            ).fetchall()
        return [Citation(**{**dict(row), "places": json.loads(row["places"])}) for row in rows]

    def entries(self, keys: Iterable[str]) -> tuple[dict[str, Item], LibraryContent]:
        """Entries by key, and the library that they are in."""
        content = self._content()
        return {item.key: item for item in content.get(list(dict.fromkeys(keys)))}, content

    def matches(self, entries: Iterable[str], library: str) -> dict[str, Matches]:
        """What is known about the entries in a library, by the entry."""
        found: dict[str, Matches] = {}
        if own := self.library:
            with self._context.libraries.open(own).read() as connection:
                rows = connection.execute(
                    f"SELECT entry, key, is_same FROM reference_extraction_matches WHERE entry IN {_LIST} AND library = ?",
                    (json.dumps(list(entries)), library),
                ).fetchall()
            for row in rows:
                matches = found.setdefault(row["entry"], Matches([], []))
                (matches.same if row["is_same"] else matches.different).append(row["key"])
        return found

    def entries_of(self, item: Item, library: str, content: LibraryContent) -> list[str]:
        """The entries that are the same publication as an item of a library."""
        if not (own := self.library):
            return []
        with self._context.libraries.open(own).read() as connection:
            rows = connection.execute(
                "SELECT entry, is_same FROM reference_extraction_matches WHERE library = ? AND key = ?",
                (library, item.key),
            ).fetchall()
        found = {row["entry"] for row in rows if row["is_same"]}
        different = {row["entry"] for row in rows if not row["is_same"]}
        entry = self._indexes.use(own, self._content(), lambda index: index.same(publication_of(item, content.schema)))
        return sorted(found | ({entry} if entry and entry not in different else set()))

    # Writing

    def keep(
        self, library: str, item: str, references: Sequence[ExtractedReference], service: str, attachment: str
    ) -> int:
        """Store what an item cites, and return how many publications are new for this item.

        Args:
            library: Library of the citing item
            item: Its key
            references: What was found
            service: Name of the service
            attachment: Key of the PDF, or an empty text
        """
        with self.lock:
            content = self._content()
            changes: list[ItemChange] = []

            def assign(index: Index) -> list[str]:
                return [_entry_for(reference, content, index, changes) for reference in references]

            entries = self._indexes.use(self.library, content, assign)
            failed = {result.key for result in content.save(changes) if result.status is not Status.SAVED}
            # They were only added to the index to recognize repetitions, which it learns from the library too
            for key in failed:
                self._context.logger.warning("An extracted reference could not be stored: %s", key)
            if failed:
                self._indexes.forget(self.library)
            known = {citation.entry: citation for citation in self.cited_by(library, item)}
            now = datetime.now(UTC).isoformat(timespec="seconds")
            found: dict[str, Citation] = {}
            for entry, reference in zip(entries, references, strict=True):
                if entry in failed:
                    continue
                old = found.get(entry) or known.get(entry)
                new = Citation(0, library, item, entry, reference.text, [reference.place], service, attachment, now)
                found[entry] = _joined(old, new)
            with self._context.libraries.open(self.library).write() as connection:
                connection.executemany(
                    """
                    INSERT INTO reference_extraction_citations
                        (library, item, entry, text, places, service, attachment, found)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (library, item, entry) DO UPDATE SET text = excluded.text, places = excluded.places
                    """,
                    [
                        (
                            each.library,
                            each.item,
                            each.entry,
                            each.text,
                            json.dumps(each.places, ensure_ascii=False),
                            each.service,
                            each.attachment,
                            each.found,
                        )
                        for each in found.values()
                    ],
                )
            return len(found.keys() - known.keys())

    def match(self, library: str, keys: Iterable[tuple[str, str]], is_same: bool) -> None:
        """Remember that entries are items of a library, or that they are not.

        Args:
            library: ID of the library
            keys: Entries, each with the key of the item
            is_same: What is known about them
        """
        with self._context.libraries.open(self.library).write() as connection:
            connection.executemany(
                "INSERT OR REPLACE INTO reference_extraction_matches (entry, library, key, is_same) VALUES (?, ?, ?, ?)",
                [(entry, library, key, is_same) for entry, key in keys],
            )

    def remove(self, library: str, item: str, citations: Iterable[int]) -> None:
        """Forget that an item cites something. Entries that nobody cites any more are deleted."""
        if own := self.library:
            with self.lock:
                with self._context.libraries.open(own).write() as connection:
                    wanted = (json.dumps(list(citations)), library, item)
                    rows = connection.execute(
                        f"DELETE FROM reference_extraction_citations WHERE id IN {_LIST} AND library = ? AND item = ? RETURNING entry",
                        wanted,
                    ).fetchall()
                removed = {row["entry"] for row in rows}
                self._delete_entries(removed - {citation.entry for citation in self.citing(removed)})

    def join(self, entry: str, other: str) -> None:
        """Make one entry of two that are the same publication.

        Args:
            entry: Is deleted
            other: Gets everything that cites the first one
        """
        with self.lock:
            present = {(each.library, each.item): each for each in self.citing([other])}
            with self._context.libraries.open(self.library).write() as connection:
                for citation in self.citing([entry]):
                    twin = present.get((citation.library, citation.item))
                    if twin:
                        joined = _joined(twin, citation)
                        connection.execute(
                            "UPDATE reference_extraction_citations SET text = ?, places = ? WHERE id = ?",
                            (joined.text, json.dumps(joined.places, ensure_ascii=False), twin.id),
                        )
                        connection.execute("DELETE FROM reference_extraction_citations WHERE id = ?", (citation.id,))
                connection.execute(
                    "UPDATE reference_extraction_citations SET entry = ? WHERE entry = ?", (other, entry)
                )
                connection.execute(
                    """
                    INSERT OR IGNORE INTO reference_extraction_matches (entry, library, key, is_same)
                    SELECT ?, library, key, is_same FROM reference_extraction_matches WHERE entry = ?
                    """,
                    (other, entry),
                )
            self._delete_entries([entry])

    def _delete_entries(self, keys: Iterable[str]) -> None:
        entries, content = self.entries(keys)
        content.delete({key: item.version for key, item in entries.items()})
        self._forget_records(entries)

    def _forget_records(self, entries: Iterable[str]) -> None:
        with self._context.libraries.open(self.library).write() as connection:
            for table in ("searches", "records", "rejections"):
                connection.execute(
                    f"DELETE FROM reference_extraction_{table} WHERE entry IN {_LIST}", (json.dumps(list(entries)),)
                )

    # Following other changes

    def items_deleted(self, library: str, changed: Sequence[str], open_library: Callable[[], LibraryContent]) -> None:
        """Forget what items cite that do not exist any more. Their entries stay.

        Args:
            library: Where something has changed
            changed: Keys of the items. If it is empty, all could have changed
            open_library: Returns its content, if it is needed
        """
        own = self.library
        if not own:
            return
        column = "entry" if library == own else "item"
        with self._context.libraries.open(own).read() as connection:
            rows = connection.execute(
                f"SELECT DISTINCT {column} AS key FROM reference_extraction_citations WHERE ? IN ('', library)",
                ("" if library == own else library,),
            ).fetchall()
        used = {row["key"] for row in rows}
        wanted = list(used & set(changed)) if changed else list(used)
        if not wanted:
            return
        gone = set(wanted) - {item.key for item in open_library().get(wanted)}
        if gone:
            if library == own:
                self._forget_records(gone)
            self._forget(
                f"{column} IN {_LIST} AND ? IN ('', library)",
                json.dumps(list(gone)),
                "" if column == "entry" else library,
            )

    def library_deleted(self, library: str) -> None:
        """Forget what the items of a library cite."""
        if self.library:
            self._forget("library = ?", library)
            with self._context.libraries.open(self.library).write() as connection:
                connection.execute("DELETE FROM reference_extraction_matches WHERE library = ?", (library,))

    def _forget(self, condition: str, *values: str) -> None:
        with self._context.libraries.open(self.library).write() as connection:
            connection.execute(f"DELETE FROM reference_extraction_citations WHERE {condition}", values)


def _entry_for(reference: ExtractedReference, content: LibraryContent, index: Index, changes: list[ItemChange]) -> str:
    """The key of the entry for a reference. If there is none, a new item is added to the changes."""
    wanted = reference.item.model_copy(update={"folders": None, "parent": None, "statements": None})
    change = adapt(wanted, content.schema) or adapt(wanted.model_copy(update={"type": "document"}), content.schema)
    assert change
    change.key = new_key()
    work = publication_of(as_item(change), content.schema)
    present = index.same(work) or index.similar(work)
    if present:
        return present
    changes.append(change)
    index.put(change.key, work)
    return change.key


def as_item(change: ItemChange) -> Item:
    """A change as an item, to compare it with others."""
    creators = [{**creator.model_dump(), "name": ""} for creator in change.creators or []]
    return Item.model_validate(
        {
            "key": change.key or "",
            "version": 0,
            "type": change.type,
            "fields": change.fields,
            "creators": creators,
            "created": "",
            "modified": "",
        }
    )


def _joined(old: Citation | None, new: Citation) -> Citation:
    """The same citation, found again."""
    if old is None:
        return replace(new, places=[place for place in new.places if place])
    places = list(dict.fromkeys([*old.places, *(place for place in new.places if place)]))
    texts = list(dict.fromkeys(text for text in (*old.text.split("\n"), new.text.replace("\n", " ")) if text))
    return replace(old, places=places, text="\n".join(texts))
