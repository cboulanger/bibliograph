"""Links items with their records in databases, and compares them. Plugins connect the databases with `ItemSources`.

A link is a statement of the item: `schema:sameAs`, with the address that the database itself gives to its record. It shows
where data comes from, which a DOI does not.
"""

from bibliograph.plugin_api import (
    SAME_RECORD,
    CurrentUser,
    InvalidRequest,
    Item,
    ItemSource,
    ItemSources,
    LibraryContent,
    LibraryStore,
    NotFound,
    ObjectKind,
    Permission,
    ServiceUnavailable,
    User,
    WorkId,
    get,
    title_of,
    work_address,
    work_id,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, ValidationError

from .comparing import Difference, compare
from .searching import doi_of_item, plain, queries_for, search

SHOWN_CREATORS = 3


class Database(BaseModel):
    """A service with records."""

    id: str
    label: str


class Record(BaseModel):
    """A record that an item is linked with."""

    address: str
    database: Database


class Records(BaseModel):
    """What identifies the publication of an item."""

    doi: str
    """Address of the DOI, or an empty text. It comes from the field, and names no database"""
    records: list[Record]
    """The links with databases that are switched on. The statements have the same address as object"""
    can_search: bool
    """Whether the item has something to search for"""


class FoundRecord(BaseModel):
    """A record that could describe the item."""

    address: str
    title: str
    creators: str
    date: str
    details: str
    """What distinguishes editions: edition, publisher and the like"""
    is_certain: bool
    """It is the only one with the DOI of the item"""


class Comparison(BaseModel):
    """A record beside the item."""

    database: Database
    page: str
    """Page about the record, for users"""
    type: str
    """What the record describes. It can be another type than that of the item"""
    differences: list[Difference]


class Plugin(BasePlugin):
    """The server side of the plugin."""

    def _sources(self) -> list[ItemSource]:
        sources = [source for plugin in self.context.services(ItemSources) for source in plugin.sources()]
        return sorted((each for each in sources if each.has_records), key=lambda each: each.label.casefold())

    def _source_of(self, address: str) -> ItemSource | None:
        return next((source for source in self._sources() if source.record_address(address)), None)

    def _open(self, library: str, key: str, user: User) -> tuple[LibraryContent, Item]:
        content = self.context.service(LibraryStore).open(library, user)
        items = content.get([key])
        if not items:
            raise NotFound("This item does not exist any more")
        return content, items[0]

    @get("/databases")
    def list_databases(self) -> list[Database]:
        """All databases, sorted by name."""
        return [_database(source) for source in self._sources()]

    @get("/libraries/{library}/items/{key}/records", Permission.VIEW)
    def list_records(self, library: str, key: str, user: CurrentUser) -> Records:
        """The records that an item is linked with. Asks no database."""
        content, item = self._open(library, key, user)
        records = []
        for statement in item.statements:
            is_link = statement.predicate == SAME_RECORD and statement.kind is ObjectKind.IRI and not statement.subject
            source = self._source_of(statement.object) if is_link else None
            if source:
                records.append(Record(address=statement.object, database=_database(source)))
        doi = work_address(work_id(WorkId.DOI, doi_of_item(item, content.schema)) or "")
        return Records(doi=doi, records=records, can_search=bool(queries_for(item, content.schema)))

    @get("/libraries/{library}/items/{key}/found", Permission.EDIT)
    def find_records(self, library: str, key: str, database: str, user: CurrentUser) -> list[FoundRecord]:
        """Ask one database for the records of an item. Nothing is stored."""
        source = next((each for each in self._sources() if each.id == database), None)
        if source is None:
            raise InvalidRequest(f"There is no database '{database}'")
        content, item = self._open(library, key, user)
        try:
            records, is_certain = search(source, item, content.schema)
        except ValidationError as error:
            raise ServiceUnavailable(f"The answer of {source.label} cannot be read") from error
        result = []
        for found in records:
            fields = found.item.fields
            names = [creator.family for creator in found.item.creators or []]
            details = [fields.get(name, "") for name in ("publicationTitle", "edition", "place", "publisher")]
            result.append(
                FoundRecord(
                    address=found.record,
                    title=plain(title_of(found.item)),
                    creators=", ".join(names[:SHOWN_CREATORS]) + (" et al." if len(names) > SHOWN_CREATORS else ""),
                    date=fields.get("date", ""),
                    details=", ".join(filter(None, details)),
                    is_certain=is_certain,
                )
            )
        return result

    @get("/libraries/{library}/items/{key}/comparison", Permission.VIEW)
    def compare_record(self, library: str, key: str, address: str, user: CurrentUser) -> Comparison:
        """Fetch a record, and find out how it differs from the item."""
        source = self._source_of(address)
        if source is None:
            raise InvalidRequest("No database that is switched on has this address")
        content, item = self._open(library, key, user)
        known = source.record_address(address) or address
        try:
            found = source.fetch(known)
        except ValidationError as error:
            raise ServiceUnavailable(f"The answer of {source.label} cannot be read") from error
        return Comparison(
            database=_database(source),
            page=found.url,
            type=found.item.type or "",
            differences=compare(item, found.item, content.schema),
        )


def _database(source: ItemSource) -> Database:
    return Database(id=source.id, label=source.label)
