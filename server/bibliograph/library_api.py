"""What the content of a library looks like, and the interfaces around it.

The core does not use this module. It is here because plugins share it, and plugins do not import each other:

- `LibraryStore` gives access to the content of all libraries. The plugin that keeps the content provides it; plugins that
  work with references or folders use it with `context.service(LibraryStore)`.
- `QueryLanguage` translates what users enter to search for something.
- `FileFormats` adds formats for import and export.
- `ItemSources` adds services in which users search for items to import.
- `Authorities` knows the names of persons, organisations, journals and places from authority files.
- `AuthoritySources` adds authority files to it.
- `Vocabularies` adds predicates for the statements of items, such as "cites".
- `LibraryProvider` connects libraries whose content belongs to another system, such as Zotero. Usually, the store keeps a
  copy of them in the file of the library, so reading, sorting and searching work the same way for all libraries.
- `ArchivePart` adds what a plugin keeps in the file of a library to an archive of the library.
- `RestoreStep` changes older content before it comes back.
"""

import hashlib
import html
import re
import secrets
import sqlite3
import unicodedata
from abc import ABC, abstractmethod
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from enum import StrEnum
from html.parser import HTMLParser
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, JsonValue, model_validator

from bibliograph.access import User
from bibliograph.errors import InvalidRequest, NotFound
from bibliograph.events import Event, LibraryEvent
from bibliograph.libraries import Library

_KEY = re.compile(r"[A-Za-z0-9_-]{1,64}")
_PID = re.compile(r"[a-z][a-z0-9+.-]{0,30}:[^\s<>\"]{1,400}")
_IRI = re.compile(r"[A-Za-z][A-Za-z0-9+.-]{0,30}:[^\x00-\x20<>\"{}|\\^`]{1,1000}")
_ITEM = re.compile(r"([a-z0-9][a-z0-9_-]{0,63}/)?[A-Za-z0-9_-]{1,64}")
_LANGUAGE = re.compile(r"[A-Za-z]{1,8}(-[A-Za-z0-9]{1,8}){0,8}")


KEY_LETTERS = "23456789ABCDEFGHIJKLMNPQRSTUVWXYZ"
"""Letters of new keys: those of Zotero, which accepts keys that the client has chosen"""


def new_key() -> str:
    """A random key for an item or folder."""
    return "".join(secrets.choice(KEY_LETTERS) for _ in range(8))


def sort_text(text: str) -> str:
    """The text without case and accents, so that `Ä` comes next to `A`. Searches compare the same texts."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(character for character in decomposed if not unicodedata.combining(character)).strip()


def words_of(text: str) -> list[str]:
    """The words of a text in lower case, without any other characters, as `AuthoritySource.search` receives them."""
    letters = unicodedata.normalize("NFC", text)
    return "".join(character if character.isalnum() else " " for character in letters).lower().split()


class _NoteParser(HTMLParser):
    """Collects the texts of a note, with line breaks between its blocks."""

    BLOCKS = frozenset({"p", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "tr"})
    HIDDEN = frozenset({"script", "style"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.HIDDEN:
            self._hidden += 1
        elif tag == "br" or tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.HIDDEN:
            self._hidden = max(0, self._hidden - 1)
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._hidden:
            # In HTML, line breaks are spaces
            self.parts.append(data.replace("\n", " "))


def note_text(note: str) -> str:
    """The plain text of a note. Notes are HTML, as in Zotero."""
    parser = _NoteParser()
    parser.feed(note)
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.parts).split("\n"))
    return "\n".join(line for line in lines if line)


def note_from_text(text: str) -> str:
    """A note with a paragraph for each line of a plain text."""
    return "".join(f"<p>{html.escape(line.strip(), quote=False)}</p>" for line in text.splitlines() if line.strip())


def _check_key(value: str) -> str:
    if not _KEY.fullmatch(value):
        raise ValueError("A key consists of up to 64 letters, digits, '-' and '_'")
    return value


def _check_pid(value: str) -> str:
    if not _PID.fullmatch(value):
        raise ValueError("A persistent identifier is a URI, such as 'https://orcid.org/…' or 'urn:uuid:…'")
    return value


Key = Annotated[str, AfterValidator(_check_key)]
"""ID of an item or folder. It is unique only within its library"""

Pid = Annotated[str, AfterValidator(_check_pid)]
"""Persistent identifier of a person, organisation, journal, publisher or place, as a URI"""

Pids = Annotated[list[Pid], AfterValidator(lambda pids: list(dict.fromkeys(pids))), Field(max_length=20)]
"""Identifiers of the same in several authority files, without repetitions. The first one supplies the name"""


def _check_iri(value: str) -> str:
    if not _IRI.fullmatch(value):
        raise ValueError("This is not a full address (IRI), such as 'http://purl.org/dc/terms/subject'")
    return value


Iri = Annotated[str, AfterValidator(_check_iri)]
"""Address of anything in a knowledge graph. It is never abbreviated"""

ShortText = Annotated[str, Field(max_length=1000)]
LongText = Annotated[str, Field(max_length=500_000)]


# Schema


class EntityKind(StrEnum):
    """What a name can stand for."""

    PERSON = "person"
    ORGANIZATION = "organization"
    JOURNAL = "journal"
    PUBLISHER = "publisher"
    PLACE = "place"
    LICENSE = "license"
    """Also a statement about the rights, such as public domain"""
    LANGUAGE = "language"
    CATALOG = "catalog"
    """A library catalogue or another database that has records of publications"""


class FieldInfo(BaseModel):
    """A field of items."""

    kind: Literal["text", "long", "date", "url"] = "text"
    names: EntityKind | None = None
    """What the field names. Such a field can have a persistent identifier"""
    base: str | None = None
    """General field that this one specializes, for example `title` for the name of a law"""


class TypeInfo(BaseModel):
    """A type of items."""

    fields: list[str]
    """In the order of the form"""
    creators: list[str]
    """Roles of persons and organisations; the first one is the most important"""


class Labels(BaseModel):
    """Names of types, fields and roles in one language."""

    types: dict[str, str]
    fields: dict[str, str]
    creators: dict[str, str]


class Schema(BaseModel):
    """The types of items in a library and their fields. The editor builds its form from this."""

    types: dict[str, TypeInfo]
    fields: dict[str, FieldInfo]
    labels: dict[str, Labels]
    """By language. There is always `en`"""
    identifiers: bool = True
    """Whether names in this library can have persistent identifiers"""
    statements: bool = True
    """Whether items in this library can have statements"""

    def fields_for(self, base: str) -> list[str]:
        """All fields for something general such as the title, whatever the types call them."""
        return [name for name, info in self.fields.items() if name == base or info.base == base]

    def field_for(self, item_type: str, base: str) -> str | None:
        """The field in which a type keeps the title, the date or another general field."""
        info = self.types.get(item_type)
        for name in info.fields if info else ():
            if name == base or self.fields[name].base == base:
                return name
        return None


# Items, folders and entities


class Creator(BaseModel):
    """Somebody who has contributed to an item."""

    role: str = Field(max_length=100)
    family: ShortText
    """Family name as printed, or the whole name if `given` is null"""
    given: ShortText | None = None
    """Given name as printed. Null if the name has only one part, as for organisations"""
    pids: Pids = []
    """The name stands for these entries, which are all the same person or organisation"""


class ShownCreator(Creator):
    """A creator together with the name that belongs to the identifier."""

    name: str
    """For lists and search: the first name that is known for the identifiers, or else the printed name. Citations use the printed name"""


class ObjectKind(StrEnum):
    """What a statement points to."""

    ITEM = "item"
    IRI = "iri"
    TEXT = "text"


class Qualifier(BaseModel):
    """A predicate with its object."""

    model_config = ConfigDict(extra="forbid")

    predicate: Iri
    kind: ObjectKind
    object: ShortText
    """The key of an item, or `library/key` if it is in another library; an IRI; or a text"""
    datatype: Iri | Literal[""] = ""
    """Type of a text, for example `http://www.w3.org/2001/XMLSchema#date`. Empty: just a text"""
    language: str = ""
    """Language of a text, for example `en`"""

    @model_validator(mode="after")
    def _check_object(self) -> Self:
        if self.kind is ObjectKind.ITEM and not _ITEM.fullmatch(self.object):
            raise ValueError("An item is stated as 'key' or 'library/key'")
        if self.kind is ObjectKind.IRI:
            _check_iri(self.object)
        if self.kind is ObjectKind.TEXT and not self.object.strip():
            raise ValueError("The text is empty")
        if (self.datatype or self.language) and self.kind is not ObjectKind.TEXT:
            raise ValueError("Only a text has a type or a language")
        if self.datatype and self.language:
            raise ValueError("A text has either a type or a language")
        if self.language and not _LANGUAGE.fullmatch(self.language):
            raise ValueError("A language is stated by its code, such as 'en' or 'de-CH'")
        return self


class Statement(Qualifier):
    """What an item says as a triple of a knowledge graph: subject, predicate and object.

    A plain statement is identified by its content. An item has it only once.
    """

    id: Iri | Literal[""] = ""
    """Only for statements with qualifiers, because the same triple can be true in two periods. The store assigns it"""
    subject: Iri | Literal[""] = ""
    """Empty: the item. Otherwise, the item is the source of a statement about something else"""
    qualifiers: Annotated[list[Qualifier], Field(max_length=100)] = []
    """What is said about the statement, for example when it is true, or a page"""


class ItemContent(BaseModel):
    """What users and providers write."""

    type: str
    parent: Key | None = None
    """Item that a note or an attachment belongs to"""
    fields: dict[str, str] = {}
    """Values as printed; empty fields are missing"""
    pids: dict[str, list[str]] = {}
    """Persistent identifiers of fields that contain a name"""
    creators: list[Creator] = []
    tags: list[str] = []
    folders: list[str] = []
    statements: list[Statement] = []
    trashed: bool = False
    """The item is in the trash, together with its notes and attachments. It keeps its folders"""


class Item(ItemContent):
    """An item as it is stored."""

    key: str
    version: int
    """Changes with every change of the item. State it when you change the item"""
    creators: list[ShownCreator] = []  # type: ignore[assignment]
    names: dict[str, str] = {}
    """Names that belong to the identifiers in `pids`"""
    created: str
    modified: str
    """Time in UTC, in ISO format"""


class ItemChange(BaseModel):
    """A new item, or a change of an existing one. What is missing here stays as it is."""

    model_config = ConfigDict(extra="forbid")

    key: Key | None = None
    """Null: the store chooses the key of the new item"""
    version: int = 0
    """The version that the change is based on, 0 for a new item. If there is a newer one, nothing is changed"""
    type: str | None = None
    parent: Key | None = None
    fields: dict[str, LongText] = {}
    """Fields to change. An empty value removes the field"""
    pids: dict[str, Pids] = {}
    """Identifiers to change, all of a field at once. An empty list removes them"""
    creators: Annotated[list[Creator], Field(max_length=5000)] | None = None
    """All creators in their order"""
    tags: Annotated[list[ShortText], Field(max_length=1000)] | None = None
    folders: Annotated[list[Key], Field(max_length=1000)] | None = None
    statements: Annotated[list[Statement], Field(max_length=1000)] | None = None
    """All statements in their order"""
    trashed: bool | None = None


class ItemRow(BaseModel):
    """What a table shows of an item."""

    key: str
    version: int
    type: str
    title: str
    creators: str
    year: str
    publication: str
    modified: str


class SortKey(StrEnum):
    """Columns by which items can be sorted."""

    CREATORS = "creators"
    TITLE = "title"
    YEAR = "year"
    PUBLICATION = "publication"
    TYPE = "type"
    MODIFIED = "modified"


class ItemQuery(BaseModel):
    """Which items to find."""

    model_config = ConfigDict(extra="forbid")

    folder: Key | None = None
    """Only items in this folder"""
    parent: Key | None = None
    """Only the notes and attachments of this item. Otherwise, these are left out"""
    pids: Pids = []
    """Only items that contain one of these identifiers or an equivalent one, see `Authorities`"""
    trashed: bool = False
    """Only items in the trash. Otherwise, these are left out"""
    among: Annotated[str, Field(max_length=100)] | None = None
    """Only items of the `ItemSet` with this ID"""
    search: Annotated[str, Field(max_length=1000)] = ""
    """What to search for, in the language of the `QueryLanguage`"""
    sort: SortKey = SortKey.CREATORS
    descending: bool = False
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=100, ge=1, le=1000)


# Conditions of a search


class Words(BaseModel):
    """Words that follow each other, without regard to case and accents."""

    text: str
    exact: bool = False
    """Whether the last word is complete. Otherwise, it can be the beginning of a word"""
    places: frozenset[str] | None = None
    """Where to look: `field:<name>`, `role:<name>` for persons, or `tags`. Null: everywhere"""


class Years(BaseModel):
    """A range of years. Null: no limit at this end."""

    first: str | None
    last: str | None


class Types(BaseModel):
    """Items of one of these types."""

    types: frozenset[str]


class AllOf(BaseModel):
    """All conditions are true."""

    parts: "list[Search]"


class AnyOf(BaseModel):
    """At least one condition is true."""

    parts: "list[Search]"


class NoneOf(BaseModel):
    """No condition is true."""

    parts: "list[Search]"


Search = Words | Years | Types | AllOf | AnyOf | NoneOf
"""A condition that items fulfil, usually made of others"""

for _model in (AllOf, AnyOf, NoneOf):
    _model.model_rebuild()


class ItemPage(BaseModel):
    """A part of the items that were found."""

    total: int
    items: list[ItemRow]


class Folder(BaseModel):
    """A folder. An item can be in several."""

    key: str
    version: int
    name: str
    parent: str | None = None


class FolderChange(BaseModel):
    """A new folder, or a change of an existing one, see `ItemChange`. Null as `parent` moves it to the top."""

    model_config = ConfigDict(extra="forbid")

    key: Key | None = None
    version: int = 0
    name: Annotated[str, Field(max_length=255)] | None = None
    parent: Key | None = None


class Entity(BaseModel):
    """What a library knows about a person, organisation, journal, publisher or place.

    For those that no authority file lists, and for names that differ from it in this library.
    """

    pid: Pid
    kind: EntityKind
    name: Annotated[str, Field(min_length=1, max_length=1000)]
    """Name for lists and search, for example `Smith, Jane`"""
    note: ShortText = ""
    """Distinguishes entities with the same name"""


class Status(StrEnum):
    """Result of writing one object."""

    SAVED = "saved"
    CONFLICT = "conflict"
    """Somebody else has changed the object. The result contains its current state"""
    MISSING = "missing"
    """The object does not exist, or not any more"""
    INVALID = "invalid"
    """The values do not make sense"""
    REFUSED = "refused"
    """The other system has not accepted the change"""


class WriteResult[T](BaseModel):
    """What has happened to one object. The others in the same call are not affected."""

    key: str
    status: Status
    current: T | None = None
    """The object after the change, or with `CONFLICT` as somebody else has left it"""
    message: str = ""


class Changes(BaseModel):
    """What has changed since a version of the library."""

    version: int
    """Ask with this version the next time"""
    items: list[str]
    folders: list[str]
    deleted_items: list[str]
    deleted_folders: list[str]


class LibraryChanged(LibraryEvent, name="library.changed"):
    """The content of a library has changed. Emitted by the store."""

    version: int
    items: tuple[str, ...] = ()
    """Keys of the items that were changed or deleted. Empty with `many`"""
    many: bool = False
    """More items have changed than the event can list"""
    folders: bool = False
    names: bool = False
    """Names of entities have changed"""


class ContributionsDeleted(Event):
    """An administrator has deleted in all libraries who has created and changed items. Emitted by the store."""


@dataclass(frozen=True)
class Contribution:
    """Somebody has created or changed an item. This never leaves Bibliograph, see `private_predicates`."""

    person: str
    """ID of a user, or of somebody whom only another system knows, see `PeopleDirectory`"""
    action: Literal["created", "modified"]
    time: str
    """In UTC, in ISO format. For changes the latest one of this person. Empty if it is not known"""
    name: str = ""
    """In the other system. Empty for users"""
    address: str = ""
    """Of a page about this person in the other system. Empty for users, or if there is none"""


@dataclass(frozen=True)
class ItemFile:
    """The file of an attachment. It exists only as long as the context that has returned it."""

    path: Path
    name: str
    media_type: str


@dataclass(frozen=True)
class OriginalItem:
    """An item that comes with its key and its dates, for example from an archive."""

    content: ItemChange
    """All of it, with the key"""
    created: str
    modified: str
    """Time in ISO format"""
    open_file: Callable[[], AbstractContextManager[ItemFile]] | None = None
    """Opens the file of an attachment, if it has one"""


# Interfaces


class Files:
    """The files of attachments. Whatever stores none leaves these methods as they are.

    An attachment with a file has its name in the field `filename`.
    """

    def can_add_files(self) -> bool:
        """Whether the user can add files."""
        return False

    def open_file(self, key: str) -> AbstractContextManager[ItemFile]:
        """The file of an attachment.

        Raises:
            NotFound: If there is none
        """
        raise NotFound("There is no such file")

    def add_file(self, source: Path, name: str, media_type: str, parent: str | None, key: str = "") -> str:
        """Store a file as a new attachment, and return its key.

        Args:
            source: The file. It is copied
            name: Its name
            media_type: For example `application/pdf`
            parent: Key of the item that it belongs to. None: it stands on its own
            key: For the attachment, see `new_key()`. Empty: a random one
        """
        raise InvalidRequest("This library cannot store files")

    def replace_file(self, key: str, source: Path, seen: str) -> None:
        """Change the content of the file of an attachment. Whoever can add files can do this too.

        Args:
            key: Key of the attachment
            source: The new file. It is copied
            seen: The version that the change is based on, see `file_version`

        Raises:
            NotFound: If there is no file
            Conflict: If it is another file now
        """
        raise InvalidRequest("This library cannot store files")


def file_version(path: Path) -> str:
    """The version of a file: its MD5 checksum, by which Zotero recognizes files too."""
    with path.open("rb") as file:
        return hashlib.file_digest(file, lambda: hashlib.md5(usedforsecurity=False)).hexdigest()


class LibraryContent(Files, ABC):
    """The content of one library, for one user. The caller has checked the rights of the user.

    All methods block and can take long if the content belongs to another system. Call them in a thread.
    """

    @property
    @abstractmethod
    def schema(self) -> Schema:
        """Types and fields."""

    @abstractmethod
    def can_edit(self) -> bool:
        """Whether the system that the content belongs to lets the user change it."""

    def can_read_all(self) -> bool:
        """Whether reading all items is fast. It is not if there is no copy of them, and another system has to be asked."""
        return True

    @abstractmethod
    def find(self, query: ItemQuery) -> ItemPage:
        """Search and sort items."""

    @abstractmethod
    def find_keys(self, query: ItemQuery) -> list[str]:
        """The keys of all items that `find` would return, in this order. Ignores `offset` and `limit`."""

    @abstractmethod
    def get(self, keys: Sequence[str]) -> list[Item]:
        """Items by their keys, in the same order. Those that do not exist are left out."""

    @abstractmethod
    def children(self, keys: Sequence[str]) -> list[Item]:
        """The notes and attachments of items, which have these keys as `parent`, the oldest first. Those in the trash are left out."""

    def referring(self, objects: Sequence[str]) -> list[Item]:
        """The items with a statement that has one of these objects, see `Qualifier.object`. Those in the trash are left out.

        A library that cannot find them returns nothing.
        """
        return []

    def contributions(self, keys: Sequence[str]) -> dict[str, list[Contribution]]:
        """Who has created and changed items, by their keys: first the creator, then the others, the latest first.

        Only for members of the library. A library that does not know it returns nothing.
        """
        return {}

    @abstractmethod
    def save(self, changes: Sequence[ItemChange]) -> list[WriteResult[Item]]:
        """Create and change items, any number at once."""

    @abstractmethod
    def delete(self, versions: Mapping[str, int]) -> list[WriteResult[Item]]:
        """Delete items with their notes and attachments.

        Args:
            versions: Keys of the items, with the version that the user knows
        """

    @abstractmethod
    def folders(self) -> list[Folder]:
        """All folders, sorted by name."""

    @abstractmethod
    def count_by_folder(self) -> dict[str, int]:
        """How many items are in each folder, by the keys of the folders. Those below it and the trash do not count.

        Folders without items are left out.
        """

    @abstractmethod
    def save_folders(self, changes: Sequence[FolderChange]) -> list[WriteResult[Folder]]:
        """Create and change folders."""

    @abstractmethod
    def delete_folders(self, versions: Mapping[str, int]) -> list[WriteResult[Folder]]:
        """Delete folders and those in them. The items stay in the library."""

    @abstractmethod
    def entities(self, kind: EntityKind | None = None) -> list[Entity]:
        """What the library itself knows about names, sorted by name."""

    @abstractmethod
    def save_entity(self, entity: Entity) -> None:
        """Add or replace an entity. All items with its identifier show the new name."""

    @abstractmethod
    def delete_entity(self, pid: str) -> None:
        """Forget an entity. Items keep the identifier."""

    @abstractmethod
    def changes(self, since: int) -> Changes:
        """What has changed after a version of the library."""

    @abstractmethod
    def refresh(self) -> None:
        """Fetch what has changed in the other system. Does nothing for libraries that have none."""


class QueryLanguage(ABC):
    """Understands what users enter to search for something."""

    @abstractmethod
    def parse(self, text: str, schema: Schema) -> Search | None:
        """Translate a search, or return None if the text contains no condition.

        Raises:
            InvalidRequest: If the text makes no sense, with a message for the user
        """


class ItemSet(ABC):
    """Items that only a plugin can determine, such as duplicates.

    With `ItemQuery.among`, they can be shown, sorted and searched like those in a folder.
    """

    id: str
    """The ID of the plugin, or starts with it and a hyphen"""

    @abstractmethod
    def keys(self, library: str, content: LibraryContent, user: User | None) -> Collection[str]:
        """The keys of the items. Called for each part of a list, so keep the result until the library changes.

        Args:
            library: ID of the library
            content: Its content
            user: Who asks. The items must not depend on what this user cannot see. None: the application itself
        """


class LibraryStore(ABC):
    """Gives access to the content of libraries."""

    @property
    @abstractmethod
    def schema(self) -> Schema:
        """Types and fields of local libraries. They are those of Zotero."""

    @abstractmethod
    def open(self, library_id: str, user: User | None) -> LibraryContent:
        """The content of a library.

        Args:
            library_id: ID of the library
            user: On whose behalf, with rights that were checked before. None: for the application itself, for example
                to refresh a library in the background
        """

    @abstractmethod
    def fill(
        self,
        library_id: str,
        folders: Sequence[Folder],
        items: Iterable[OriginalItem],
        entities: Iterable[Entity] = (),
        user: User | None = None,
    ) -> None:
        """Write the whole content of a new library, with given keys and dates. Either everything is stored or nothing.

        Args:
            library_id: ID of an empty library whose content belongs to Bibliograph itself
            folders: In any order. Their versions do not matter
            items: Notes and attachments come after the item that they belong to
            entities: Names that the library itself has given
            user: Who counts as the creator of the items. None: nobody

        Raises:
            InvalidRequest: If something does not make sense, with a message that names the item
            Conflict: If the library is not empty
        """


class FileContent(BaseModel):
    """What was found in a file."""

    items: list[ItemChange]
    """New items without keys. Notes follow the item they belong to, and both have a key then"""
    problems: list[str] = []
    """What could not be read, as messages for the user"""


class FileFormat(ABC):
    """A format of files with items."""

    id: str
    label: str
    extensions: tuple[str, ...]
    """Endings of file names, such as `.bib`. The first one is for new files"""
    media_type: str
    can_read: bool = True
    """Whether files in this format can be imported. If not, only `write` is needed"""

    def recognizes(self, text: str) -> bool:
        """Whether a text looks like this format, for files with another ending."""
        return False

    def read(self, text: str, schema: Schema) -> FileContent:
        """Read a file. Mistakes in one place do not stop the rest."""
        raise NotImplementedError

    @abstractmethod
    def write(self, items: Sequence[Item], schema: Schema, notes: Mapping[str, Sequence[str]], library: str) -> str:
        """The content of a file with these items. Names are written as printed.

        Args:
            items: What to write, without notes and attachments
            schema: Types and fields
            notes: The notes as plain text, by the keys of their items
            library: ID of the library that the items are in

        Raises:
            InvalidRequest: If something is missing, for example a setting
        """


class FileFormats(ABC):
    """The formats that a plugin adds."""

    @abstractmethod
    def formats(self) -> Sequence[FileFormat]:
        """All formats."""


SAME_RECORD = "http://schema.org/sameAs"
"""Predicate of the statement that links an item with its record in a database, such as Crossref"""


class FoundItem(BaseModel):
    """An item that another service has found."""

    id: str
    """ID in the service"""
    item: ItemChange
    """A new item in the words of Zotero's schema, without key. General fields such as `publicationTitle` or `publisher`
    are enough: they are replaced by those that the type has"""
    url: str = ""
    """Page about the item"""
    record: str = ""
    """Address of the record in the service, as `ItemSource.record_address` returns it. Empty if the service has none"""


class FoundPage(BaseModel):
    """A part of what another service has found."""

    total: int
    items: list[FoundItem]


class WantedWork(BaseModel):
    """What is known about a publication that a service should find."""

    type: str
    """As in Zotero, so that a service can leave out what it does not have, such as articles"""
    title: str
    main_title: str
    """The title without the subtitle, which many references and services leave out"""
    author: str
    """Family name of the first author or editor"""
    year: str = ""
    """Other editions have another one, so it should not exclude anything"""


class ItemSource(ABC):
    """A service in which users search for items."""

    id: str
    """Unique among all sources. It starts with the ID of the plugin"""
    label: str
    """Name of the service"""

    @abstractmethod
    def search(self, text: str, offset: int, limit: int) -> FoundPage:
        """Search for words or, if the text is one, for an identifier such as a DOI. Blocks.

        Raises:
            ServiceUnavailable: If the service does not answer. `context.web` does this
        """

    def find_work(self, work: WantedWork, limit: int) -> FoundPage:
        """Records that could describe a publication. Blocks.

        Override it if the service can search for title and author separately, which finds more. The caller compares the
        records with the publication, and calls one certain only if `total` says that it has seen all of them. A service
        that sorts by similarity instead of leaving out what does not fit returns the number of records as `total`.

        Raises:
            ServiceUnavailable: If the service does not answer
        """
        return self.search(f"{work.title} {work.author}", 0, limit)

    suggested_place: int = 50
    """Where the service stands among all databases until an administrator changes the order. Lower numbers come first"""

    pace: float = 0.2
    """Seconds between two requests if many publications are looked up. Take what the terms of use of the service say"""

    has_records: bool = False
    """Whether items can be linked with the records of this service. It then has the next two methods too"""

    def record_address(self, text: str) -> str | None:
        """The address of a record of this service in its one form, or None if the text is none. Sends no request.

        The address belongs to the service itself, so that it shows where data comes from. That of a DOI does not.
        """
        return None

    def fetch(self, address: str) -> FoundItem:
        """The record with an address that `record_address` has returned. Blocks.

        Raises:
            NotFound: If the service does not have it
            ServiceUnavailable: If the service does not answer
        """
        raise NotFound(f"{self.label} has no records")


class ItemSources(ABC):
    """The sources that a plugin adds."""

    @abstractmethod
    def sources(self) -> Sequence[ItemSource]:
        """All sources. Called for each request, because settings can change."""


class LibraryRestored(Event):
    """The whole content of a library was replaced by an older one. Tell the clients what they have to load again."""

    library: str


class LibrarySnapshots(ABC):
    """Knows the older versions of libraries to which administrators can return.

    Whoever keeps something outside of the file of a library, such as files of attachments, deletes it only when no snapshot
    needs it any more. `SnapshotsChanged` tells when to look.
    """

    @abstractmethod
    def read_all(self, library: str) -> Iterator[sqlite3.Connection]:
        """Open the snapshots of a library one after the other, to read. Tables of later versions of a plugin are missing."""


class SnapshotsChanged(Event):
    """Snapshots of a library were deleted, or it was the time to make a new one."""

    library: str


class RestoreStep(ABC):
    """Changes older content before it replaces the present one.

    Implement it if the file of a library has tables that must not go back in time, such as numbers of versions.
    """

    @abstractmethod
    def adjust(self, current: sqlite3.Connection, restored: sqlite3.Connection) -> None:
        """Change the older content.

        Args:
            current: The present content, to read
            restored: The older content, in a transaction. All migrations were applied
        """


class ArchivePart(ABC):
    """What a plugin keeps in the file of a library, for archives from which the library can be created again.

    Without it, an archive lacks these data, and users are told so.
    """

    @abstractmethod
    def write(self, library: str) -> JsonValue:
        """The data of a library, in a form that later versions of the plugin can read. None: nothing has to be kept."""

    @abstractmethod
    def read(self, library: str, data: JsonValue) -> None:
        """Store the data in a new library, whose items and folders are there already.

        Args:
            library: Its ID, which can be another one than before
            data: What `write` has returned. Check it, because the archive can come from anybody

        Raises:
            InvalidRequest: If the data are wrong. The library is not created then
        """


class NamesChanged(Event):
    """`Authorities` has other names than before. The store shows them then."""

    pids: tuple[str, ...] = ()
    """Empty: possibly all, for example because the plugin has just been switched on"""


class Authorities(ABC):
    """What authority files know about persons, organisations, journals, publishers and places.

    Names that a library itself has given come first, see `Entity`.
    """

    @abstractmethod
    def names(self, pids: Iterable[str]) -> dict[str, Entity]:
        """What is known at the moment, by identifier. Returns at once.

        The rest is fetched in the background if an authority file has it. `NamesChanged` tells when it is there.
        """

    @abstractmethod
    def equivalents(self, pid: str) -> list[str]:
        """This identifier and all others that stand for the same, for example an ORCID iD and a number of the GND."""

    @abstractmethod
    def facts(self, pids: Iterable[str]) -> dict[str, list[Statement]]:
        """What the authority files say about entries, by identifier. Returns at once, as `names`."""


class AuthorityRecord(Entity):
    """An entry in an authority file."""

    equivalents: list[str] = []
    """Identifiers in other files, or other numbers of the same journal"""
    facts: list[Statement] = []
    """What the file says about the entry, for questions to the knowledge graph. Use `date_fact` and the like"""


class AuthoritySource(ABC):
    """An authority file. The methods block, and raise `ServiceUnavailable` if the service does not answer."""

    id: str
    """Unique among all sources. In a plugin with one source, the ID of the plugin"""
    label: str
    """Name of the file"""
    kinds: frozenset[EntityKind]
    """What it has entries for"""
    prefix: str
    """How its identifiers begin. No other source has the same"""
    suggested_place: int = 50
    """Where the file stands among all others until an administrator changes the order. Lower numbers come first"""

    def is_ready(self) -> bool:
        """Whether it can be asked."""
        return True

    @abstractmethod
    def pid(self, text: str) -> str | None:
        """The identifier in our form if the text is one of this file, or None."""

    @abstractmethod
    def search(self, words: Sequence[str], kind: EntityKind, limit: int) -> list[AuthorityRecord]:
        """Entries with a name, best first.

        Args:
            words: At least one, in lower case and without any other characters, so that they cannot change the query
            kind: One of `kinds`
            limit: At most so many
        """

    @abstractmethod
    def fetch(self, pid: str) -> AuthorityRecord:
        """One entry, with the same note as in the results of a search.

        Raises:
            NotFound: If the file does not have it
        """


class AuthoritySources(ABC):
    """The authority files that a plugin adds. Emit `NamesChanged` when the plugin starts, so that names are fetched."""

    @abstractmethod
    def authority_sources(self) -> Sequence[AuthoritySource]:
        """All files. Called for each request."""


class AuthoritySourceChanged(Event):
    """An `AuthoritySource` may answer now although it did not before, for example because of a new setting.

    Entries that wait for another attempt are then fetched at once.
    """

    prefix: str
    """That of the source"""


class Term(BaseModel):
    """A predicate that a vocabulary offers."""

    iri: Iri
    labels: dict[str, str]
    """By language. There is always `en`. They continue a sentence that begins with the item, such as `cites`"""
    inverse: dict[str, str]
    """The same, read from the object, such as `is cited by`"""
    expects: ObjectKind = ObjectKind.ITEM
    """What the object usually is. Others are not refused"""
    qualifies: bool = False
    """Whether the predicate says something about a statement, such as a page or a source, and not about an item"""
    is_date: bool = False
    """Whether the object is a date. The client checks it then"""
    is_private: bool = False
    """Whether statements with this predicate never leave Bibliograph, see `Vocabularies.private_predicates`"""


class Vocabulary(BaseModel):
    """Predicates with a common namespace."""

    prefix: str
    """Short form of the namespace, for example `cito`"""
    namespace: Iri
    label: str
    acronym: str = ""
    """Short name that users see beside each term, for example `CiTO`. Empty: the prefix"""
    terms: list[Term]


class Vocabularies(ABC):
    """The vocabularies that a plugin adds. They supply labels and suggestions, and never restrict what can be stated."""

    @abstractmethod
    def vocabularies(self) -> Sequence[Vocabulary]:
        """All vocabularies. Called for each request."""

    def private_predicates(self) -> Collection[str]:
        """The addresses of predicates whose statements stay inside: no export, no copy and no other system contains them.

        They need not be in a vocabulary of the plugin. Without an implementation, these are its private terms.
        """
        return {term.iri for each in self.vocabularies() for term in each.terms if term.is_private}


class ItemAddresses(ABC):
    """Knows the addresses that another system gives to its items. Those of our own libraries follow from a setting."""

    @abstractmethod
    def prefix(self, library: str) -> str | None:
        """What the addresses of all items in a library begin with. The key follows.

        None if the library does not belong to this system, or if it has no addresses.
        """


class RemotePerson(BaseModel):
    """Somebody who has worked in another system."""

    id: str
    """`<plugin>:<ID>`, which never changes"""
    name: str = ""
    address: str = ""
    """Address of a page about this person. Empty if there is none"""


class RemoteItem(BaseModel):
    """An item in another system. Identifiers of names stay in Bibliograph, statements depend on `keeps_statements`."""

    key: str
    version: int
    content: ItemContent
    has_statements: bool = True
    """False: `content.statements` says nothing. In a change, those of the item stay as they are. In an answer, the other system cannot read them at the moment, and the store keeps those that it knows"""
    removed_statements: list[Statement] = []
    """In a change: what the item had before, and shall not have any more. What else is missing in `content.statements` was not known here"""
    created: str = ""
    modified: str = ""
    created_by: RemotePerson | None = None
    """In an answer: who has created the item in the other system. None: not known"""
    modified_by: RemotePerson | None = None
    """In an answer: who has changed it last, unless the change came from Bibliograph. None: not known"""
    modified_by_at: str = ""
    """When this person has changed it. Empty: not known"""


class RemoteFolder(BaseModel):
    """A folder in another system."""

    key: str
    version: int
    name: str
    parent: str | None = None


class RemoteChanges(BaseModel):
    """What has changed in another system."""

    version: int
    items: list[RemoteItem] = []
    folders: list[RemoteFolder] = []
    deleted_items: list[str] = []
    deleted_folders: list[str] = []


class RemoteResult(BaseModel):
    """What the other system says about one object."""

    status: Status
    version: int = 0
    """The new version if the object was saved"""
    message: str = ""
    changed_others: bool = False
    """Whether other items have changed too, so that the store asks for them"""


class RemoteLibrary(Files, ABC):
    """One library in another system, with the credentials of one user. The methods block.

    Versions are numbers that grow with every change in the library. Raise a `BibliographError` if the system cannot be
    reached; then nothing is changed.
    """

    batch_size = 50
    """How many objects the system accepts in one call"""
    keeps_statements = False
    """Whether the system stores the statements of items. Otherwise, only the copy in Bibliograph has them"""

    @abstractmethod
    def can_edit(self) -> bool:
        """Whether the user may write. Called often, so remember the answer."""

    @abstractmethod
    def changes(self, since: int) -> RemoteChanges:
        """Everything that has changed after a version, or everything there is after version 0."""

    @abstractmethod
    def write_items(self, items: Sequence[RemoteItem]) -> list[RemoteResult]:
        """Create or replace items. `version` is the one the change is based on, 0 for new items.

        Returns:
            One result for each item, in the same order. `CONFLICT` if there is a newer version
        """

    @abstractmethod
    def write_folders(self, folders: Sequence[RemoteFolder]) -> list[RemoteResult]:
        """Create or replace folders, see `write_items`."""

    @abstractmethod
    def delete_items(self, versions: Mapping[str, int]) -> list[RemoteResult]:
        """Delete items with their children. An item that does not exist any more counts as saved."""

    @abstractmethod
    def delete_folders(self, versions: Mapping[str, int]) -> list[RemoteResult]:
        """Delete folders and those in them, see `delete_items`."""


class LibraryProvider(ABC):
    """Connects libraries of one kind with the system that their content belongs to."""

    kind: str
    """Libraries created with this kind belong to the provider"""
    label: str = ""
    """Name of the kind for users, for example the name of the other system"""

    @property
    @abstractmethod
    def schema(self) -> Schema:
        """Types and fields of all libraries of this kind."""

    # Libraries that use something of their owner, such as a key

    def sharing_notice(self, library: Library) -> dict[str, str]:
        """What its owner should know before others can use the library, by language. Empty if there is nothing."""
        return {}

    def check_owner(self, library: Library, user: User) -> None:
        """Raise `InvalidRequest` if a user cannot become the owner of a library, for example because a key is missing."""
        return

    def owner_changed(self, library: Library) -> None:
        """Called when a library belongs to another user."""
        return

    def web_page(self, library: Library) -> str:
        """Address of a page about the library in the other system, for users. Empty if there is none."""
        return ""

    @abstractmethod
    def open(self, library: Library, user: User | None) -> RemoteLibrary | LibraryContent:
        """Connect with a library. If a secret of the user is missing, let `SecretRequired` pass.

        Return a `RemoteLibrary`, and the store keeps a copy of the content, which it uses to read, sort and search. Or
        return a `LibraryContent` to answer everything yourself.

        Args:
            library: The library
            user: See `LibraryStore.open`
        """
