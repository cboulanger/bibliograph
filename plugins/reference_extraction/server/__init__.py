"""Finds the references in the PDF of an item, and keeps them until the user adds them to the library.

Plugins connect services that read PDFs with `ReferenceExtractors`.
"""

import asyncio
import shutil
import sqlite3
import tempfile
import time
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from threading import Event as Flag
from typing import Annotated

from bibliograph.plugin_api import (
    SAME_RECORD,
    Access,
    ClientEvent,
    CurrentUser,
    Extraction,
    ExtractorsChanged,
    File,
    InvalidRequest,
    Item,
    ItemChange,
    JobContext,
    KeptReference,
    KeptReferences,
    LibraryChanged,
    LibraryContent,
    LibraryDeleted,
    LibraryEvent,
    LibraryRestored,
    LibraryStore,
    NoTextLayer,
    NotFound,
    ObjectKind,
    Permission,
    PluginSettings,
    RecordDatabase,
    RecordState,
    ReferenceExtractor,
    ReferenceExtractors,
    ReferenceState,
    Right,
    SettingField,
    Statement,
    Status,
    User,
    adapt,
    add_citation,
    get,
    job,
    label_of,
    migration,
    on,
    on_start,
    post,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from fastapi import Body, Query
from pydantic import BaseModel, Field, JsonValue

from .archive import Archive, Citation
from .indexes import Indexes
from .pdf import MAX_SIZE, check_pdf, describe_damage
from .records import Record, Records, copy_of, suggestions
from .references import References
from .tables import create, create_for_records

FILE_NAME = "filename"
MAX_WAITING = 20
"""PDFs whose job has not started"""
MAX_REFERENCES = 2000
"""In one request"""
ATTEMPTS = 3
"""How often a change is tried again if somebody else was faster"""
SHOW_AFTER = 3.0
"""Seconds between two events while records are looked up"""

FIELDS = [
    SettingField(
        id="keep_all",
        kind="boolean",
        default=True,
        labels={
            "en": "Keep references that are not in the library",
            "de": "Literaturangaben behalten, die nicht in der Bibliothek sind",
        },
        help={
            "en": "They are stored in the library “Cited references”, which only administrators can open. Users can add them to their library at any time. If this is switched off, only references are listed that the library has already.",
            "de": "Sie werden in der Bibliothek „Cited references“ gespeichert, die nur Administratoren öffnen können. Benutzer können sie jederzeit in ihre Bibliothek übernehmen. Wenn das ausgeschaltet ist, werden nur Literaturangaben aufgeführt, die die Bibliothek schon hat.",
        },
    ),
    SettingField(
        id="find_records",
        kind="boolean",
        default=False,
        labels={
            "en": "Find records after each extraction",
            "de": "Nach jeder Extraktion Datensätze suchen",
        },
        help={
            "en": "Author, title and identifiers of all references are then sent to the databases that have a tick in the settings of the plugin “Records”. Some databases have daily limits. If this is switched off, users start the search with a button.",
            "de": "Autor, Titel und Kennungen aller Literaturangaben werden dann an die Datenbanken gesendet, die in den Einstellungen des Plugins „Datensätze“ einen Haken haben. Manche Datenbanken haben tägliche Grenzen. Wenn das ausgeschaltet ist, starten Benutzer die Suche mit einem Knopf.",
        },
    ),
]


class ServiceInfo(BaseModel):
    """A service that finds references."""

    id: str
    label: str
    description: dict[str, str]


class Wanted(BaseModel):
    """What to read."""

    service: str
    attachment: str
    """Key of an attachment of the item"""


class ReadJob(BaseModel):
    """The parameters of the job. The PDF is not among them, because the job queue would store it."""

    library: str
    item: str
    attachment: str
    service: str
    """Name of the service"""
    username: str
    content: str


class Started(BaseModel):
    """A job that was started. Events tell about its progress."""

    job: str


class Found(BaseModel):
    """The result of the job."""

    found: int
    """References in the document"""
    new: int
    """Those that were not known for this item yet"""
    left_out: int
    """Those that are not in the library, if the settings say not to keep them"""
    problems: list[str]
    search: str = ""
    """The job that looks up the references, if the settings say so"""


class SearchWanted(BaseModel):
    """Which references to look up in databases."""

    reference: int | None = None
    """Only this one, again. Otherwise all that are not in the library and were not looked up yet"""


class SearchJob(BaseModel):
    """The parameters of the job that looks up references."""

    library: str
    item: str
    username: str
    entries: list[str]


class Searched(BaseModel):
    """The result of the job that looks up references."""

    searched: int
    found: int
    """References with the data of a record now"""
    suggested: int
    """Those that a user has to decide about"""
    missing: int
    problems: list[str]


class SuggestedRecord(BaseModel):
    """A record that could describe a reference."""

    address: str
    page: str
    database: str
    """Name of the database"""
    creators: str
    title: str
    date: str
    details: str
    is_other_edition: bool


class RecordDecision(BaseModel):
    """Which of the suggested records describes a reference."""

    reference: int
    address: str = Field(default="", max_length=2000)
    """Empty: none of them"""


class OneReference(BaseModel):
    """A reference of an item."""

    reference: int


class Chosen(BaseModel):
    """Some references of an item."""

    references: list[int] = Field(min_length=1, max_length=MAX_REFERENCES)


class Addition(Chosen):
    """References to add to the library."""

    folder: str | None = None
    """For the new items"""


class Added(BaseModel):
    """What has happened."""

    items: list[str]
    """Keys of the new items"""
    relations: int
    problems: list[str]


class Decision(BaseModel):
    """Whether a reference is the similar item of the library."""

    reference: int
    key: str
    is_same: bool


class ReferencesChanged(LibraryEvent, name="reference_extraction.changed"):
    """The references of an item have changed."""

    item: str


class ServicesChanged(ClientEvent, name="reference_extraction.services_changed"):
    """There are other services than before."""

    def visible_to(self, user: User, access: Access) -> bool:
        """For all users. It says nothing about the services."""
        return True


@dataclass(frozen=True)
class Waiting:
    """What a job shall read."""

    extraction: Extraction
    needs_text: bool
    directory: tempfile.TemporaryDirectory[str]

    @property
    def pdf(self) -> Path:
        """The file."""
        return Path(self.directory.name) / "document.pdf"


class Stopped(Exception):
    """The user has cancelled the job."""


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @migration(File.LIBRARY, 1)
    def create_tables(self, connection: sqlite3.Connection) -> None:
        """Who cites what."""
        create(connection)

    @migration(File.LIBRARY, 2)
    def create_tables_for_records(self, connection: sqlite3.Connection) -> None:
        """What databases know about the entries."""
        create_for_records(connection)

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """Whether everything is kept."""
        self._settings = PluginSettings(self.context.plugin_id, self.context.settings, FIELDS)
        return self._settings

    @provides(KeptReferences)
    def kept_references(self) -> KeptReferences:
        """For the pages that list citations."""
        self._indexes = Indexes()
        self._archive = Archive(self.context, self._indexes)
        self._records = Records(self.context, self._archive, self._indexes)
        self._references = References(self.context, self._archive, self._indexes, self._records)
        return self._references

    @on_start
    def start(self) -> None:
        """Prepare the memory for what jobs shall read."""
        self._waiting: dict[str, Waiting] = {}

        def forget() -> None:
            while self._waiting:
                self._waiting.popitem()[1].directory.cleanup()

        self.context.on_stop(forget)

    # Following other changes

    @on(LibraryChanged)
    def notice_change(self, event: LibraryChanged) -> None:
        """Forget what deleted items cite."""
        store = self.context.service(LibraryStore)
        self._archive.items_deleted(event.library, event.items, lambda: store.open(event.library, None))

    @on(LibraryDeleted)
    def notice_deleted_library(self, event: LibraryDeleted) -> None:
        """Forget what the items of the library cite."""
        self._indexes.forget(event.library)
        self._archive.library_deleted(event.library)

    @on(LibraryRestored)
    def notice_restored_library(self, event: LibraryRestored) -> None:
        """Items can have disappeared without a trace."""
        self._indexes.forget(event.library)

    @get("/libraries/{library}/items/{key}/label", Permission.VIEW)
    def describe_item(self, library: str, key: str, user: CurrentUser) -> str:
        """An item in one line, to compare it with a reference."""
        content = self.context.service(LibraryStore).open(library, user)
        return label_of(_item(content, key), content.schema)

    @on(ExtractorsChanged)
    def notice_services(self, event: ExtractorsChanged) -> None:
        """Let the clients ask again."""
        self.context.emit(ServicesChanged())

    # Extracting

    def _extractors(self) -> dict[str, ReferenceExtractor]:
        services = self.context.services(ReferenceExtractors)
        return {extractor.id: extractor for service in services for extractor in service.extractors()}

    @get("/libraries/{library}/services", Permission.EDIT)
    def list_services(self, library: str, user: CurrentUser) -> list[ServiceInfo]:
        """The services that this user can use for this library, sorted by name."""
        offered = [each for each in self._extractors().values() if each.is_offered(user, library)]
        offered.sort(key=lambda each: each.label.casefold())
        return [ServiceInfo(id=each.id, label=each.label, description=each.description) for each in offered]

    @post("/libraries/{library}/items/{key}/extractions", Permission.EDIT)
    async def extract(self, library: str, key: str, wanted: Wanted, user: CurrentUser) -> Started:
        """Find the references in an attachment."""

        def fill(path: Path) -> object:
            content = self.context.service(LibraryStore).open(library, user)
            if key not in {item.parent for item in content.get([wanted.attachment])}:
                raise NotFound("The item has no such attachment")
            with content.open_file(wanted.attachment) as file:
                return shutil.copyfile(file.path, path)

        return await self._start(library, key, wanted.service, user, fill, lambda _: wanted.attachment)

    @post("/libraries/{library}/items/{key}/pdfs", Permission.EDIT)
    async def extract_from_file(
        self,
        library: str,
        key: str,
        service: Annotated[str, Query(max_length=200)],
        name: Annotated[str, Query(min_length=1, max_length=200)],
        content: Annotated[bytes, Body(media_type="application/pdf")],
        user: CurrentUser,
    ) -> Started:
        """Find the references in a PDF from the computer of the user. It is attached to the item if the library stores files."""
        if len(content) > MAX_SIZE:
            raise InvalidRequest(f"The PDF is too large. It can have at most {MAX_SIZE // 1_000_000} MB")

        def attach(path: Path) -> str:
            target = self.context.service(LibraryStore).open(library, user)
            return target.add_file(path, name, "application/pdf", key) if target.can_add_files() else ""

        return await self._start(library, key, service, user, lambda path: path.write_bytes(content), attach)

    async def _start(
        self,
        library: str,
        key: str,
        service: str,
        user: CurrentUser,
        fill: Callable[[Path], object],
        attach: Callable[[Path], str],
    ) -> Started:
        """Check everything while the user waits, and start the job.

        Args:
            library: ID of the library
            key: The citing item
            service: ID of the service
            user: Who has asked
            fill: Writes the PDF to a path
            attach: Returns the key of the attachment, after the PDF was checked. A PDF without text is attached too
        """
        extractor = self._extractors().get(service)
        if extractor is None or not extractor.is_offered(user, library):
            raise InvalidRequest("This service is not available")

        def prepare() -> tuple[Waiting, str]:
            _item(self.context.service(LibraryStore).open(library, user), key)
            waiting = Waiting(extractor.prepare(user, library), extractor.needs_text, tempfile.TemporaryDirectory())
            try:
                fill(waiting.pdf)
                try:
                    check_pdf(waiting.pdf, extractor.needs_text)
                except NoTextLayer as error:
                    # The client can offer to recognize the text of the attachment
                    raise NoTextLayer(error.message, attachment=attach(waiting.pdf)) from error
                return waiting, attach(waiting.pdf)
            except BaseException:
                waiting.directory.cleanup()
                raise

        waiting, attachment = await asyncio.to_thread(prepare)
        content = uuid.uuid4().hex
        while len(self._waiting) >= MAX_WAITING:
            self._waiting.pop(next(iter(self._waiting))).directory.cleanup()
        self._waiting[content] = waiting
        params = ReadJob(
            library=library,
            item=key,
            attachment=attachment,
            service=extractor.label,
            username=user.username,
            content=content,
        )
        started = await self.context.submit_job("read", params, user)
        return Started(job=started.id)

    @job("read", max_concurrent=2)
    async def read(self, context: JobContext, params: ReadJob) -> JsonValue:
        """Run the service, and store what it finds in one step at the end."""
        waiting = self._waiting.pop(params.content, None)
        if waiting is None:
            raise InvalidRequest("The server was restarted. Please try again")
        stopped = Flag()

        def work() -> Found:
            # The directory is deleted only when the service has stopped to read
            with waiting.directory:
                return self._read(context, params, waiting, stopped)

        try:
            found = await asyncio.to_thread(work)
        finally:
            # A thread cannot be cancelled, but it can stop at the next step
            stopped.set()
        if self._settings.flag("find_records"):
            user = self.context.access.find_user(params.username)
            found.search = await self._search(params.library, params.item, SearchWanted(), user)
        return found.model_dump(mode="json")

    def _read(self, context: JobContext, params: ReadJob, waiting: Waiting, stopped: Flag) -> Found:
        def progress(done: int, total: int) -> None:
            if stopped.is_set():
                raise Stopped
            context.report_threadsafe(done=done, total=total)

        extracted = waiting.extraction.run(waiting.pdf, progress)
        if stopped.is_set():
            raise Stopped
        user = self.context.access.find_user(params.username)
        self.context.access.require(user, params.library, Right.EDIT)
        content = self.context.service(LibraryStore).open(params.library, user)
        citing = _item(content, params.item)
        references = self._references.without(citing, content, extracted.references)
        kept = references
        if not self._settings.flag("keep_all"):
            kept = self._references.only_known(params.library, content, references)
        new = self._archive.keep(params.library, params.item, kept, params.service, params.attachment) if kept else 0
        self.context.emit(ReferencesChanged(library=params.library, item=params.item))
        damage = describe_damage(waiting.pdf) if waiting.needs_text else ""
        problems = [*extracted.problems, *([damage] if damage else [])]
        return Found(found=len(references), new=new, left_out=len(references) - len(kept), problems=problems)

    # Looking up records

    @get("/libraries/{library}/databases", Permission.EDIT)
    def list_databases(self, library: str) -> list[RecordDatabase]:
        """The databases that are asked, in their order. Without any, there is nothing to offer."""
        return list(self._records.databases())

    @post("/libraries/{library}/items/{key}/searches", Permission.EDIT)
    async def find_records(self, library: str, key: str, wanted: SearchWanted, user: CurrentUser) -> Started:
        """Look up references of an item in the databases."""
        job_id = await self._search(library, key, wanted, user)
        if not job_id:
            raise InvalidRequest("There is nothing to look up")
        return Started(job=job_id)

    async def _search(self, library: str, key: str, wanted: SearchWanted, user: User) -> str:
        """Start the job, and return its ID, or an empty text if there is nothing to do."""

        def choose() -> list[str]:
            if not self._records.databases():
                return []
            content = self.context.service(LibraryStore).open(library, user)
            if wanted.reference is not None:
                [citation] = self._chosen(library, key, [wanted.reference])
                self._records.forget_searches(citation.entry)
                return [citation.entry]
            citations = self._archive.cited_by(library, key)
            entry_of = {citation.id: citation.entry for citation in citations}
            return [
                entry_of[each.id]
                for each in self._references.describe(library, key, content, citations)
                if each.record is RecordState.OPEN and each.state in (ReferenceState.UNKNOWN, ReferenceState.SIMILAR)
            ]

        entries = await asyncio.to_thread(choose)
        if not entries:
            return ""
        params = SearchJob(library=library, item=key, username=user.username, entries=entries)
        started = await self.context.submit_job("find", params, user)
        job_id: str = started.id
        return job_id

    @job("find", max_concurrent=2)
    async def find(self, context: JobContext, params: SearchJob) -> JsonValue:
        """Ask the databases, and store each answer at once, so that nothing is lost if the job ends early."""
        stopped = Flag()
        try:
            found = await asyncio.to_thread(self._find, context, params, stopped)
        finally:
            stopped.set()
        return found.model_dump(mode="json")

    def _find(self, context: JobContext, params: SearchJob, stopped: Flag) -> Searched:
        user = self.context.access.find_user(params.username)
        self.context.access.require(user, params.library, Right.EDIT)
        finder = self._records.finder()
        if finder is None:
            raise InvalidRequest("There is no plugin that looks up records")
        entries, archive = self._archive.entries(params.entries)
        shown = time.monotonic()

        def progress(done: int) -> None:
            nonlocal shown
            context.report_threadsafe(done=done, total=len(entries))
            if time.monotonic() - shown > SHOW_AFTER:
                shown = time.monotonic()
                self.context.emit(ReferencesChanged(library=params.library, item=params.item))

        context.report_threadsafe(done=0, total=len(entries))
        keeper = self._records.keeper()
        try:
            problems = finder.find_all(list(entries.values()), archive.schema, keeper, stopped, progress)
        finally:
            self._emit_changes(params.library, params.item, keeper.changed)
        remaining, _ = self._archive.entries([*entries, *keeper.changed])
        states = [state for state, _ in self._records.states(remaining, archive.schema).values()]
        return Searched(
            searched=len(entries),
            found=states.count(RecordState.FOUND),
            suggested=states.count(RecordState.SUGGESTED),
            missing=states.count(RecordState.MISSING),
            problems=problems,
        )

    def _emit_changes(self, library: str, item: str, entries: Iterable[str]) -> None:
        """Tell about an item, and about all others that cite the same publications."""
        others = ((citation.library, citation.item) for citation in self._archive.citing(entries))
        for each in dict.fromkeys([(library, item), *others]):
            self.context.emit(ReferencesChanged(library=each[0], item=each[1]))

    @get("/libraries/{library}/items/{key}/references/{reference}/records", Permission.VIEW)
    def list_suggestions(self, library: str, key: str, reference: int) -> list[SuggestedRecord]:
        """The records that could describe a reference. Asks no database."""
        [citation] = self._chosen(library, key, [reference])
        known = self._records.known([citation.entry])[citation.entry]
        return [
            SuggestedRecord(
                database=database.label,
                **found.model_dump(include=set(SuggestedRecord.model_fields) - {"database"}),
            )
            for database, found in suggestions(known, self._records.databases())
        ]

    @post("/libraries/{library}/items/{key}/records", Permission.EDIT, status_code=204)
    def choose_record(self, library: str, key: str, decision: RecordDecision) -> None:
        """Say which record describes a reference. This counts for all items that cite the publication."""
        [citation] = self._chosen(library, key, [decision.reference])
        known = self._records.known([citation.entry])[citation.entry]
        offered = suggestions(known, self._records.databases())
        if not decision.address:
            self._records.reject(citation.entry, [found.address for _, found in offered])
            self._emit_changes(library, key, [citation.entry])
            return
        chosen = next((each for each in offered if each[1].address == decision.address), None)
        if chosen is None:
            raise NotFound("This record is not suggested any more")
        changed = self._records.accept(citation.entry, chosen[0].label, chosen[1])
        if not changed:
            raise InvalidRequest("The data of this record could not be stored. Please try again")
        self._emit_changes(library, key, [changed])

    @post("/libraries/{library}/items/{key}/records/undo", Permission.EDIT, status_code=204)
    def undo_record(self, library: str, key: str, wanted: OneReference) -> None:
        """Give a reference the data from the PDF again."""
        [citation] = self._chosen(library, key, [wanted.reference])
        self._records.undo(citation.entry)
        self._emit_changes(library, key, [citation.entry])

    # What the user does with the references

    @post("/libraries/{library}/items/{key}/additions", Permission.EDIT)
    def add_references(self, library: str, key: str, wanted: Addition, user: CurrentUser) -> Added:
        """Create items for references that the library does not have, and relate the citing item to all of them."""
        content = self.context.service(LibraryStore).open(library, user)
        if not content.schema.statements:
            raise InvalidRequest("Items in this library cannot have relations")
        _item(content, key)
        citations = self._chosen(library, key, wanted.references)
        states = {each.id: each for each in self._references.describe(library, key, content, citations)}
        problems: list[str] = []
        targets: dict[int, str] = {}
        missing: list[Citation] = []
        for citation in citations:
            known = states[citation.id]
            if known.state is ReferenceState.KNOWN:
                targets[citation.id] = known.key
            elif known.state is ReferenceState.UNKNOWN:
                missing.append(citation)
            elif known.state is ReferenceState.SIMILAR:
                problems.append(f"{known.title}: please decide first whether it is the item that the library has")
        created = self._create_items(library, content, missing, wanted.folder, problems)
        targets |= created
        relations = 0
        if targets:
            by_id = {citation.id: citation for citation in citations}
            relations = _add_relations(
                content, key, [(states[number], target, by_id[number].attachment) for number, target in targets.items()]
            )
        self.context.emit(ReferencesChanged(library=library, item=key))
        return Added(items=list(created.values()), relations=relations, problems=problems)

    def _create_items(
        self,
        library: str,
        content: LibraryContent,
        citations: Sequence[Citation],
        folder: str | None,
        problems: list[str],
    ) -> dict[int, str]:
        """The keys of the new items by the citations."""
        entries, _ = self._archive.entries(citation.entry for citation in citations)
        known = self._records.known(entries)
        numbers: list[Citation] = []
        changes: list[ItemChange] = []
        for citation in citations:
            entry = entries.get(citation.entry)
            change = adapt(_new_item(entry, known[entry.key].record), content.schema) if entry else None
            if change is None:
                name = entry.type if entry else citation.text
                problems.append(f"The library cannot have this reference: {name}")
                continue
            change.folders = [folder] if folder else None
            numbers.append(citation)
            changes.append(change)
        created: dict[int, str] = {}
        for citation, result in zip(numbers, content.save(changes) if changes else [], strict=True):
            if result.status is Status.SAVED:
                created[citation.id] = result.key
            else:
                problems.append(result.message)
        entry_of = {citation.id: citation.entry for citation in numbers}
        self._archive.match(library, [(entry_of[number], new) for number, new in created.items()], True)
        return created

    @post("/libraries/{library}/items/{key}/decisions", Permission.EDIT, status_code=204)
    def decide(self, library: str, key: str, decision: Decision, user: CurrentUser) -> None:
        """Say whether a reference is the similar item of the library."""
        [citation] = self._chosen(library, key, [decision.reference])
        _item(self.context.service(LibraryStore).open(library, user), decision.key)
        self._archive.match(library, [(citation.entry, decision.key)], decision.is_same)
        self.context.emit(ReferencesChanged(library=library, item=key))

    @post("/libraries/{library}/items/{key}/removals", Permission.EDIT, status_code=204)
    def remove_references(self, library: str, key: str, chosen: Chosen) -> None:
        """Take wrong references out of the list. Relations and items stay."""
        self._archive.remove(library, key, chosen.references)
        self.context.emit(ReferencesChanged(library=library, item=key))

    def _chosen(self, library: str, key: str, numbers: Sequence[int]) -> list[Citation]:
        wanted = set(numbers)
        found = [citation for citation in self._archive.cited_by(library, key) if citation.id in wanted]
        if len(found) < len(wanted):
            raise NotFound("Some of these references do not exist any more")
        return found


def _item(content: LibraryContent, key: str) -> Item:
    items = content.get([key])
    if not items:
        raise NotFound("This item does not exist any more")
    return items[0]


def _new_item(entry: Item, record: Record | None) -> ItemChange:
    """An item with the content of an entry, linked with the record that the content is from."""
    item = copy_of(entry)
    if record:
        item.statements = [Statement(predicate=SAME_RECORD, kind=ObjectKind.IRI, object=record.address)]
    return item


def _add_relations(content: LibraryContent, key: str, wanted: Sequence[tuple[KeptReference, str, str]]) -> int:
    """Relate the citing item to others in one change, and return the number of new relations.

    Args:
        content: The library
        key: The citing item
        wanted: References, each with the key of its item and that of the PDF
    """
    for _ in range(ATTEMPTS):
        item = _item(content, key)
        statements = item.statements
        added = 0
        for reference, target, attachment in wanted:
            if target == key:
                continue
            after = add_citation(statements, target, reference.addresses, attachment, ObjectKind.ITEM)
            added += after != statements
            statements = after
        if not added:
            return 0
        [result] = content.save([ItemChange(key=key, version=item.version, statements=statements)])
        if result.status is Status.SAVED:
            return added
        if result.status is not Status.CONFLICT:
            raise InvalidRequest(result.message)
    raise InvalidRequest("Somebody else is changing the item. Please try again")
