"""Links items with their records in databases, and compares them. Plugins connect the databases with `ItemSources`.

A link is a statement of the item: `schema:sameAs`, with the address that the database itself gives to its record. It shows
where data comes from, which a DOI does not.
"""

from collections.abc import Sequence

from bibliograph.plugin_api import (
    SAME_RECORD,
    CurrentUser,
    EntryField,
    EntryFunctions,
    EntryList,
    InvalidRequest,
    Item,
    ItemSource,
    ItemSources,
    LibraryContent,
    LibraryStore,
    NotFound,
    ObjectKind,
    Permission,
    PluginSettings,
    RecordFinder,
    SettingEntry,
    SettingField,
    User,
    WorkId,
    get,
    provides,
    title_of,
    work_address,
    work_id,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, ValidationError
from reference_matching import Match

from .comparing import Difference, compare
from .finding import Finder, details_of, names_of, unreadable
from .searching import can_search, doi_of_item, plain, search

DATABASES = SettingField(
    id="databases",
    labels={"en": "Databases", "de": "Datenbanken"},
    kind="list",
    help={
        "en": "The order in which databases are asked and their records are shown. Put those first that know most of your publications and have good data. Databases without a tick are left out when many references are looked up at once, but not when a user looks for the records of a single item. Databases come from other plugins, such as OpenAlex and the library catalogues.",
        "de": "Die Reihenfolge, in der Datenbanken gefragt und ihre Datensätze gezeigt werden. An den Anfang gehören die, die die meisten Ihrer Publikationen kennen und gute Daten haben. Datenbanken ohne Haken werden ausgelassen, wenn viele Literaturangaben auf einmal gesucht werden, aber nicht, wenn ein Benutzer die Datensätze eines einzelnen Eintrags sucht. Datenbanken stammen aus anderen Plugins, etwa OpenAlex und den Bibliothekskatalogen.",
    },
    entries=EntryList(fields=[EntryField(id="name", labels={"en": "Name"}, required=True)], can_sort=True),
)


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
    """It is the only one that is the same publication, see `reference_matching.match`"""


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

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """The order of the databases."""
        self._settings = PluginSettings(
            self.context.plugin_id,
            self.context.settings,
            [DATABASES],
            entry_functions={DATABASES.id: EntryFunctions(known=self._entries)},
        )
        return self._settings

    def _entries(self) -> Sequence[SettingEntry]:
        """The databases that are switched on, in the order that their plugins suggest."""
        sources = sorted(self._connected().values(), key=lambda each: (each.suggested_place, each.label.casefold()))
        return [SettingEntry(id=source.id, values={"name": source.label}) for source in sources]

    def _connected(self) -> dict[str, ItemSource]:
        sources = (source for plugin in self.context.services(ItemSources) for source in plugin.sources())
        return {source.id: source for source in sources if source.has_records}

    def _sources(self, only_ticked: bool = False) -> list[ItemSource]:
        """The databases in the order of the administrator."""
        connected = self._connected()
        entries = [each for each in self._settings.entries(DATABASES.id) if each.enabled or not only_ticked]
        return [connected[entry.id] for entry in entries if entry.id in connected]

    @provides(RecordFinder)
    def finder(self) -> RecordFinder:
        """For plugins that look up many publications."""
        return Finder(lambda: self._sources(only_ticked=True))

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
        """All databases, in the order of the administrator."""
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
        return Records(doi=doi, records=records, can_search=can_search(item, content.schema))

    @get("/libraries/{library}/items/{key}/found", Permission.EDIT)
    def find_records(self, library: str, key: str, database: str, user: CurrentUser) -> list[FoundRecord]:
        """Ask one database for the records of an item. Nothing is stored."""
        source = next((each for each in self._sources() if each.id == database), None)
        if source is None:
            raise InvalidRequest(f"There is no database '{database}'")
        content, item = self._open(library, key, user)
        try:
            records = search(source, item, content.schema)
        except ValidationError as error:
            raise unreadable(source) from error
        result = []
        for found, fits in records:
            result.append(
                FoundRecord(
                    address=found.record,
                    title=plain(title_of(found.item)),
                    creators=names_of(found),
                    date=found.item.fields.get("date", ""),
                    details=details_of(found),
                    is_certain=fits is Match.CERTAIN,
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
            raise unreadable(source) from error
        return Comparison(
            database=_database(source),
            page=found.url,
            type=found.item.type or "",
            differences=compare(item, found.item, content.schema),
        )


def _database(source: ItemSource) -> Database:
    return Database(id=source.id, label=source.label)
