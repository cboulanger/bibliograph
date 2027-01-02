"""What a library shows to people who are no members of it."""

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager

from bibliograph.plugin_api import (
    AllOf,
    Changes,
    Entity,
    EntityKind,
    Folder,
    FolderChange,
    Forbidden,
    Item,
    ItemChange,
    ItemFile,
    ItemPage,
    ItemQuery,
    LibraryContent,
    NoneOf,
    NotFound,
    PrivatePredicates,
    Released,
    Schema,
    Search,
    Types,
    WriteResult,
    mentions,
)

from .content import Content

NOTE = "note"
"""A type, and also the field with the text of a note, which attachments can have too"""
ATTACHMENT = "attachment"
ANNOTATION = "annotation"
"""It belongs to an attachment, and its content is like a note"""

type Parse = Callable[[str, Schema], Search | None]


class PublicContent(LibraryContent):
    """Reads a library without its trash and, unless they were released, without notes and attachments.

    Nothing here tells whether something was left out or does not exist.
    """

    def __init__(
        self,
        open_content: Callable[[Parse], LibraryContent],
        parse: Parse,
        released: Released,
        private: PrivatePredicates,
    ):
        """
        Args:
            open_content: Opens the whole content, which translates searches with the given function
            parse: The usual function for this
            released: What the library shows besides its items
            private: What it never shows

        Raises:
            NotFound: If the library has no copy here. Then visitors would send requests to the other system
        """
        hidden = set[str]()
        if not released.notes:
            hidden |= {NOTE, ANNOTATION}
        if not released.files:
            hidden |= {ATTACHMENT, ANNOTATION}

        def parse_visible(text: str, schema: Schema) -> Search | None:
            search = parse(text, schema)
            condition = NoneOf(parts=[Types(types=frozenset(hidden))])
            return AllOf(parts=[search, condition] if search else [condition])

        content = open_content(parse_visible)
        if not isinstance(content, Content):
            raise NotFound("There is no such library")
        self._content = content
        self._hidden = frozenset(hidden)
        self._released = released
        self._private = private

    @property
    def schema(self) -> Schema:
        # Without these types, the client shows no pages for them
        schema = self._content.schema
        return schema.model_copy(
            update={"types": {name: each for name, each in schema.types.items() if name not in self._hidden}}
        )

    def can_edit(self) -> bool:
        return False

    def find(self, query: ItemQuery) -> ItemPage:
        return self._content.find(query) if self._may_find(query) else ItemPage(total=0, items=[])

    def find_keys(self, query: ItemQuery) -> list[str]:
        return self._content.find_keys(query) if self._may_find(query) else []

    def _may_find(self, query: ItemQuery) -> bool:
        if query.trashed or query.among is not None:
            raise Forbidden("Only members of the library can see these items")
        return query.parent is None or bool(self.get([query.parent]))

    def get(self, keys: Sequence[str]) -> list[Item]:
        return self._visible(self._content.get(keys))

    def children(self, keys: Sequence[str]) -> list[Item]:
        return self._visible(self._content.children(keys))

    def referring(self, objects: Sequence[str]) -> list[Item]:
        found = self._visible(self._content.referring(objects))
        return [item for item in found if any(mentions(each, objects) for each in item.statements)]

    def _visible(self, items: Sequence[Item]) -> list[Item]:
        items = [item for item in items if not item.trashed and item.type not in self._hidden]
        parents = list(dict.fromkeys(item.parent for item in items if item.parent))
        visible = {item.key for item in self.get(parents)} if parents else set()
        items = [self._without_note(item) for item in items if item.parent is None or item.parent in visible]
        return self._private.hide(items)

    def _without_note(self, item: Item) -> Item:
        if self._released.notes or NOTE not in item.fields:
            return item
        return item.model_copy(update={"fields": {name: text for name, text in item.fields.items() if name != NOTE}})

    def folders(self) -> list[Folder]:
        return self._content.folders()

    def count_by_folder(self) -> dict[str, int]:
        return self._content.count_by_folder(self._hidden)

    def entities(self, kind: EntityKind | None = None) -> list[Entity]:
        # What is noted about them is for those who edit the library
        return [entity.model_copy(update={"note": ""}) for entity in self._content.entities(kind)]

    def open_file(self, key: str) -> AbstractContextManager[ItemFile]:
        if not self.get([key]):
            raise NotFound("There is no such file")
        return self._content.open_file(key)

    # What only members can do

    def save(self, changes: Sequence[ItemChange]) -> list[WriteResult[Item]]:
        raise _refused()

    def delete(self, versions: Mapping[str, int]) -> list[WriteResult[Item]]:
        raise _refused()

    def save_folders(self, changes: Sequence[FolderChange]) -> list[WriteResult[Folder]]:
        raise _refused()

    def delete_folders(self, versions: Mapping[str, int]) -> list[WriteResult[Folder]]:
        raise _refused()

    def save_entity(self, entity: Entity) -> None:
        raise _refused()

    def delete_entity(self, pid: str) -> None:
        raise _refused()

    def changes(self, since: int) -> Changes:
        raise _refused()

    def refresh(self) -> None:
        raise _refused()


def _refused() -> Forbidden:
    return Forbidden("Only members of the library can do this")
