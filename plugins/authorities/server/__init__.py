"""Links names with entries in authority files, and supplies the names of these entries."""

import uuid
from collections.abc import Iterable
from enum import StrEnum

from bibliograph.plugin_api import (
    Authorities,
    AuthorityRecord,
    AuthoritySource,
    AuthoritySources,
    CurrentUser,
    Entity,
    EntityKind,
    InvalidRequest,
    LibraryStore,
    NamesChanged,
    NotFound,
    Permission,
    Pid,
    PluginSettings,
    SecretScope,
    SecretService,
    ServiceUnavailable,
    SettingField,
    SettingOption,
    ShortText,
    Statement,
    get,
    on_start,
    post,
    provides,
    put,
    sort_text,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, ValidationError

from .fetcher import Fetcher
from .gnd import GND, Gnd
from .lobid import Lobid
from .records import Records
from .sources import GeoNames, Journals, Orcid, Ror, Source, words_of

FOUND = 20
USERNAME = "geonames"
LOBID = "lobid"
OWN = "library"
"""Stands for the entries of the library itself, as a source"""
OWN_PREFIX = "urn:uuid:"
"""How their identifiers begin"""


class SourceInfo(BaseModel):
    """An authority file."""

    id: str
    label: str
    kinds: list[EntityKind]
    prefix: str
    """How its identifiers begin"""


class EntryState(StrEnum):
    """What is known about an entry."""

    KNOWN = "known"
    MISSING = "missing"
    """The authority file does not have it"""
    FAILED = "failed"
    """The authority file does not answer"""
    NO_FILE = "no_file"
    """No authority file that can be asked has such identifiers"""


class Suggestion(BaseModel):
    """Another identifier for the same, according to an authority file."""

    pid: str
    label: str
    """The authority file to which it belongs"""


class Entry(BaseModel):
    """What a linked name stands for."""

    pid: str
    state: EntryState
    name: str
    """Empty if it is not known"""
    note: str
    suggestions: list[Suggestion]


class NewEntity(BaseModel):
    """A name that no authority file has."""

    kind: EntityKind
    name: ShortText
    note: ShortText = ""


class NewName(BaseModel):
    """Another name for an entry, in one library."""

    pid: Pid
    kind: EntityKind
    name: ShortText
    """Empty: the library shall show the name of the authority file again"""


class Plugin(BasePlugin, Authorities):
    """The server side of the plugin."""

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """Which service is asked for the GND."""
        self._settings = PluginSettings(
            self.context.plugin_id,
            self.context.settings,
            [
                SettingField(
                    id="gnd",
                    kind="choice",
                    default="dnb",
                    labels={"en": "Service for the GND", "de": "Dienst für die GND"},
                    help={
                        "en": "Both have the same entries. lobid sorts results by relevance and also finds professions, but its protection against bots can block this server. After saving, the button for checking tells whether the service answers.",
                        "de": "Beide haben dieselben Einträge. lobid sortiert Treffer nach Relevanz und findet auch Berufe, aber sein Schutz vor Bots kann diesen Server aussperren. Nach dem Speichern zeigt der Knopf zum Prüfen, ob der Dienst antwortet.",
                    },
                    options=[
                        SettingOption(
                            value="dnb",
                            labels={"en": "German National Library", "de": "Deutsche Nationalbibliothek"},
                        ),
                        SettingOption(value=LOBID, labels={"en": "lobid (hbz)", "de": "lobid (hbz)"}),
                    ],
                )
            ],
            changed=self._gnd_changed,
            check=self._check_gnd,
        )
        return self._settings

    def _gnd_changed(self) -> None:
        """Do not wait with entries for which the other service did not answer."""
        self._records.retry_now(GND)
        self._fetcher.wake()

    def _check_gnd(self) -> str:
        """Search for somebody who is certainly there."""
        gnd = next(source for source in self._own_sources if source.prefix == GND and source.is_ready())
        found = gnd.search(["goethe"], EntityKind.PERSON, 1)
        return f"The service for the GND answers, for example with {found[0].name}" if found else "Nothing was found"

    @provides(Authorities)
    def authorities(self) -> Authorities:
        """The plugin that stores items asks for names."""
        self._records = Records(self.context.directory / "authorities.db")
        web = self.context.web
        self._own_sources: tuple[Source, ...] = (
            Orcid(web("ORCID", "https://pub.orcid.org/v3.0")),
            Gnd(web("GND", "https://services.dnb.de"), lambda: self._settings.text("gnd") != LOBID),
            Lobid(web("GND", "https://lobid.org"), lambda: self._settings.text("gnd") == LOBID),
            Ror(web("ROR", "https://api.ror.org/v2")),
            GeoNames(web("GeoNames", "https://secure.geonames.org"), lambda: self.context.secrets.find(USERNAME, None)),
            Journals(web("Crossref", "https://api.crossref.org")),
        )
        self._fetcher = Fetcher(
            self._records,
            self._prefixes,
            self._fetch,
            lambda pids: self.context.emit(NamesChanged(pids=pids)),
            self.context.logger,
        )
        return self

    @on_start
    def start(self) -> None:
        """Start to fetch names, and let all libraries ask for those that they need."""
        self.context.secrets.register(
            SecretService(
                USERNAME,
                {"en": "GeoNames"},
                SecretScope.INSTALLATION,
                description={
                    "en": "Optional. The name of a user of GeoNames, to link places. Web services must be enabled in the account.",
                    "de": "Optional. Der Name eines Benutzers von GeoNames, um Orte zu verknüpfen. Im Konto müssen Webdienste freigeschaltet sein.",
                },
                help_url="https://www.geonames.org/login",
            )
        )
        self.context.on_stop(self._records.close)
        self.context.on_stop(self._fetcher.stop)
        self._fetcher.start()
        self.context.emit(NamesChanged())

    # What the store asks for

    def names(self, pids: Iterable[str]) -> dict[str, Entity]:
        """Names that are known. The others are fetched."""
        ready = tuple(self._prefixes())
        wanted = [pid for pid in pids if pid.startswith(ready)]
        if wanted and self._records.want(wanted):
            self._fetcher.wake()
        return self._records.names(wanted)

    def equivalents(self, pid: str) -> list[str]:
        """Other identifiers for the same."""
        return self._records.equivalents(pid)

    def facts(self, pids: Iterable[str]) -> dict[str, list[Statement]]:
        """What the files say about entries, such as dates of life."""
        return self._records.facts(pids)

    # Routes

    @get("/sources")
    def list_sources(self) -> list[SourceInfo]:
        """The authority files that can be asked."""
        return [
            SourceInfo(id=source.id, label=source.label, kinds=sorted(source.kinds), prefix=source.prefix)
            for source in self._sources()
        ]

    @get("/libraries/{library}/found", Permission.VIEW)
    def search(self, library: str, source: str, kind: EntityKind, text: str, user: CurrentUser) -> list[Entity]:
        """Entries with a name or identifier, best first."""
        if not words_of(text) or len(text) > 500:
            raise InvalidRequest("Please enter a name")
        if source == OWN:
            words = [sort_text(word) for word in words_of(text)]
            own = self.context.service(LibraryStore).open(library, user).entities(kind)
            return [entity for entity in own if all(word in sort_text(entity.name) for word in words)][:FOUND]
        used = next((each for each in self._sources() if each.id == source), None)
        if used is None or kind not in used.kinds:
            raise InvalidRequest("This authority file cannot be asked")
        found = self._search(used, text, kind)
        for record in found:
            self._records.put(record, complete=False)
        return [Entity(**record.model_dump(include=set(Entity.model_fields))) for record in found]

    @get("/libraries/{library}/entry", Permission.VIEW)
    def describe_entry(self, library: str, pid: Pid, kind: EntityKind, user: CurrentUser) -> Entry:
        """What a linked name stands for. The authority file is asked if this is not known yet."""
        own = next(
            (each for each in self.context.service(LibraryStore).open(library, user).entities() if each.pid == pid),
            None,
        )
        state = EntryState.KNOWN if pid.startswith(OWN_PREFIX) and own else self._look_up(pid)
        record = self._records.names([pid]).get(pid)
        if record and state is EntryState.MISSING:
            state = EntryState.KNOWN  # It has disappeared from the file, but we still know it
        return Entry(
            pid=pid,
            state=state,
            name=own.name if own else record.name if record else "",
            note=own.note if own and own.note else record.note if record else "",
            suggestions=[
                Suggestion(pid=other, label=source.label)
                for other in self._records.equivalents(pid)
                if other != pid and (source := self._source_of(other)) and kind in source.kinds
            ],
        )

    @post("/libraries/{library}/entities", Permission.EDIT)
    def add_entity(self, library: str, entity: NewEntity, user: CurrentUser) -> Entity:
        """Add an entry to a library, for a name that no authority file has."""
        if not entity.name.strip():
            raise InvalidRequest("Please enter a name")
        added = Entity(pid=f"{OWN_PREFIX}{uuid.uuid4()}", kind=entity.kind, name=entity.name.strip(), note=entity.note)
        self.context.service(LibraryStore).open(library, user).save_entity(added)
        return added

    @put("/libraries/{library}/names", Permission.EDIT, status_code=204)
    def rename(self, library: str, name: NewName, user: CurrentUser) -> None:
        """Let a library show another name for an entry."""
        content = self.context.service(LibraryStore).open(library, user)
        if name.name.strip():
            content.save_entity(Entity(pid=name.pid, kind=name.kind, name=name.name.strip()))
        elif name.pid.startswith(OWN_PREFIX):
            raise InvalidRequest("Only this library knows the entry, so it needs a name")
        else:
            content.delete_entity(name.pid)

    # Helpers

    def _sources(self) -> list[AuthoritySource]:
        """Our files and those of other plugins, if they can be asked."""
        others = [source for plugin in self.context.services(AuthoritySources) for source in plugin.authority_sources()]
        return [source for source in (*self._own_sources, *others) if source.is_ready()]

    def _prefixes(self) -> list[str]:
        return [source.prefix for source in self._sources()]

    @staticmethod
    def _search(source: AuthoritySource, text: str, kind: EntityKind) -> list[AuthorityRecord]:
        pid = source.pid(text)
        if pid is None:
            wanted = _sorted_words(text)
            # Crossref has "Nature" after "Naturen" and others. The rest stays in the order of the service
            return sorted(
                source.search(words_of(text), kind, FOUND), key=lambda record: _sorted_words(record.name) != wanted
            )
        try:
            return [source.fetch(pid)]
        except NotFound:
            return []

    def _look_up(self, pid: str) -> EntryState:
        """Fetch a record unless it was fetched already."""
        if self._source_of(pid) is None:
            return EntryState.NO_FILE
        if not self._records.is_current(pid):
            try:
                if self._records.put(self._fetch(pid), complete=True):
                    self.context.emit(NamesChanged(pids=(pid,)))
            except ServiceUnavailable:
                return EntryState.FAILED
            except (NotFound, ValidationError):
                return EntryState.MISSING
        return EntryState.KNOWN if self._records.names([pid]) else EntryState.MISSING

    def _source_of(self, pid: str) -> AuthoritySource | None:
        """The authority file that can be asked for an identifier."""
        return next((each for each in self._sources() if pid.startswith(each.prefix)), None)

    def _fetch(self, pid: str) -> AuthorityRecord:
        source = self._source_of(pid)
        if source is None:
            raise NotFound("No authority file has such identifiers")
        return source.fetch(pid)


def _sorted_words(name: str) -> list[str]:
    """To compare names without regard to the order, as in `Goethe, Johann` and `Johann Goethe`."""
    return sorted(words_of(sort_text(name)))
