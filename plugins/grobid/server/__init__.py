"""Finds references in PDFs with a GROBID server. Each flavor of the server is a service of its own."""

import threading
import time
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from pathlib import Path

from bibliograph.plugin_api import (
    Creator,
    EntryField,
    EntryFunctions,
    EntryList,
    ExtractedReference,
    ExtractedReferences,
    Extraction,
    ExtractorsChanged,
    InvalidRequest,
    ItemChange,
    PluginSettings,
    ReferenceExtractor,
    ReferenceExtractors,
    SecretScope,
    SecretService,
    ServiceUnavailable,
    SettingEntry,
    SettingField,
    SettingOption,
    User,
    entries_of,
    on_start,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, JsonValue, ValidationError
from tei_references import Reference, references

from .instance import Instance, used_flavor

KEY = "grobid"
FOUND = "found"
"""Where the flavors of the server are stored"""
STANDARD = "standard"
WITHOUT_REFERENCES = {"article/light", "blank"}
"""These flavors return no references"""
FOR_FOOTNOTES = "article/footnotes-refs"
MAX_AGE = 3600.0
"""Seconds after which the flavors are read again"""

FLAVORS = SettingField(
    id="flavors",
    labels={"en": "Flavors", "de": "Varianten (Flavors)"},
    kind="list",
    help={
        "en": "Each flavor with a tick is a service in the menu “Extract references”. The list comes from the web page of the server, and “Save and check” reads it again. For articles with footnotes in law and the humanities, article/footnotes-refs is best, if your server has it.",
        "de": "Jede Variante mit einem Häkchen ist ein Dienst im Menü „Literaturangaben extrahieren“. Die Liste stammt von der Webseite des Servers, und „Speichern und prüfen“ liest sie neu. Für Aufsätze mit Fußnoten aus Recht und Geisteswissenschaften eignet sich article/footnotes-refs am besten, wenn Ihr Server es hat.",
    },
    entries=EntryList(
        fields=[
            EntryField(
                id="flavor",
                labels={"en": "Flavor", "de": "Variante (Flavor)"},
                help={
                    "en": "The name that GROBID uses. If the server does not know it, it reads PDFs with the standard models.",
                    "de": "Der Name, den GROBID verwendet. Wenn der Server ihn nicht kennt, liest er PDFs mit den Standardmodellen.",
                },
                example={"en": FOR_FOOTNOTES},
                required=True,
            ),
            EntryField(
                id="name",
                labels={"en": "Name"},
                example={"en": "Shown to users", "de": "Wird den Benutzern angezeigt"},
                required=True,
            ),
        ],
        add={"en": "Add a flavor", "de": "Variante hinzufügen"},
        edit={"en": "Edit the flavor", "de": "Variante bearbeiten"},
        known=[SettingEntry(id=STANDARD, values={"flavor": "", "name": "Standard"})],
    ),
)

FIELDS = [
    SettingField(
        id="address",
        labels={"en": "Address of the server", "de": "Adresse des Servers"},
        help={
            "en": "For example http://localhost:8070. PDFs are sent to this server. Without an address, users see nothing of this plugin. How to install GROBID: https://grobid.readthedocs.io/en/latest/Grobid-docker/",
            "de": "Zum Beispiel http://localhost:8070. PDFs werden an diesen Server geschickt. Ohne Adresse sehen Benutzer nichts von diesem Plugin. So wird GROBID installiert: https://grobid.readthedocs.io/en/latest/Grobid-docker/",
        },
    ),
    FLAVORS,
    SettingField(
        id="consolidation",
        labels={"en": "Complete references", "de": "Literaturangaben ergänzen"},
        kind="choice",
        default="0",
        help={
            "en": "GROBID can look up each reference in Crossref or biblio-glutton, depending on its own settings. This takes longer, and the references leave your server.",
            "de": "GROBID kann jede Literaturangabe in Crossref oder biblio-glutton nachschlagen, je nach seinen eigenen Einstellungen. Das dauert länger, und die Literaturangaben verlassen Ihren Server.",
        },
        options=[
            SettingOption(value="0", labels={"en": "No", "de": "Nein"}),
            SettingOption(value="2", labels={"en": "Only add the DOI", "de": "Nur die DOI ergänzen"}),
            SettingOption(value="1", labels={"en": "Replace all details", "de": "Alle Angaben ersetzen"}),
        ],
    ),
    SettingField(
        id="timeout",
        labels={"en": "Time limit in seconds", "de": "Zeitgrenze in Sekunden"},
        kind="number",
        default=300,
        minimum=10,
        maximum=3600,
        help={"en": "For one PDF.", "de": "Für ein PDF."},
    ),
]


class Found(BaseModel):
    """What the server has told about itself."""

    address: str = ""
    flavors: list[SettingEntry] = []


class Reading(Extraction):
    """Reads one PDF."""

    def __init__(self, instance: Instance, flavor: str, consolidation: str, timeout: int):
        self._instance = instance
        self._flavor = flavor
        self._consolidation = consolidation
        self._timeout = timeout

    def run(self, pdf: Path, progress: Callable[[int, int], None]) -> ExtractedReferences:
        """Send the PDF, and convert the answer. GROBID does not tell how far it is."""
        tei = self._instance.read(pdf, self._flavor, self._consolidation, self._timeout, lambda: progress(0, 0))
        found = references(tei) if tei is not None else []
        useful = [reference for reference in found if reference.says_something]
        problems = []
        if not useful:
            problems.append("No references were found")
        if len(found) > len(useful):
            problems.append(f"Left out, because they name no publication: {len(found) - len(useful)}")
        if self._flavor and tei is not None and used_flavor(tei) == "null":
            problems.append(f"The server does not know the flavor '{self._flavor}' and has used the standard models")
        return ExtractedReferences(references=[_converted(reference) for reference in useful], problems=problems)


class Extractor(ReferenceExtractor):
    """The service for one flavor."""

    def __init__(self, entry_id: str, name: str, prepare: Callable[[], Extraction]):
        self.id = f"grobid-{entry_id}"
        self.label = f"GROBID: {name}"
        self._prepare = prepare

    def prepare(self, user: User, library: str) -> Extraction:
        """All users and libraries have the same settings."""
        return self._prepare()


class Plugin(BasePlugin, ReferenceExtractors):
    """The server side of the plugin. It has no client side."""

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """Address, flavors and parameters."""
        self._reading = threading.Lock()
        self._read_at = float("-inf")
        self._settings = PluginSettings(
            self.context.plugin_id,
            self.context.settings,
            FIELDS,
            validate=_validate,
            changed=self._notice_change,
            check=self._check,
            entry_functions={FLAVORS.id: EntryFunctions(known=lambda: self._found().flavors)},
        )
        return self._settings

    @provides(ReferenceExtractors)
    def service(self) -> ReferenceExtractors:
        """The plugin `reference_extraction` asks for them."""
        return self

    @on_start
    def start(self) -> None:
        """Allow a key, and ask the server for its flavors."""
        self.context.secrets.register(
            SecretService(
                KEY,
                {"en": "GROBID"},
                SecretScope.INSTALLATION,
                description={
                    "en": "Optional. The key for a GROBID server behind a login.",
                    "de": "Optional. Der Schlüssel für einen GROBID-Server hinter einer Anmeldung.",
                },
            )
        )
        self._read_soon()

    def extractors(self) -> Sequence[ReferenceExtractor]:
        """One for each flavor with a tick."""
        if not self._settings.text("address"):
            return ()
        if time.monotonic() - self._read_at > MAX_AGE:
            self._read_soon()
        return [
            Extractor(entry.id, entry.values["name"], partial(self._prepare, entry.values["flavor"]))
            for entry in self._settings.entries(FLAVORS.id)
            if entry.enabled
        ]

    def _prepare(self, flavor: str) -> Extraction:
        settings = self._settings
        return Reading(self._instance(), flavor, settings.text("consolidation"), settings.number("timeout"))

    def _instance(self) -> Instance:
        address = _address(self._settings.text("address"))
        if not address:
            raise InvalidRequest("Please enter the address of the server")
        return Instance(self.context.web("GROBID", address), self.context.secrets.find(KEY, None))

    # Flavors

    def _address(self) -> str:
        """Read without `self._settings`, which asks for the flavors of this address."""
        return str(self.context.settings.get("address", "")).strip()

    def _found(self) -> Found:
        """What is known about the server with the present address."""
        try:
            found = Found.model_validate(self.context.settings.get(FOUND, {}))
        except ValidationError:
            return Found()
        return found if found.address == self._address() else Found()

    def _read_flavors(self, instance: Instance) -> list[SettingEntry]:
        """Ask the server, and remember the answer."""
        self._read_at = time.monotonic()
        address = self._address()
        flavors = [
            SettingEntry(
                id="".join(letter if letter.isascii() and letter.isalnum() else "-" for letter in flavor.id.lower()),
                values={"flavor": flavor.id, "name": flavor.label},
                enabled=flavor.id == FOR_FOOTNOTES,
            )
            for flavor in instance.flavors()
            if flavor.id not in WITHOUT_REFERENCES
        ]
        before = self._found()
        found = Found(address=address, flavors=flavors)
        if found != before:
            self.context.settings.set(FOUND, found.model_dump(mode="json"))
            self.context.emit(ExtractorsChanged())
        return flavors

    def _read_soon(self) -> None:
        """Ask the server in the background. If it does not answer, the last list stays."""
        if not self._settings.text("address") or not self._reading.acquire(blocking=False):
            return

        def read() -> None:
            try:
                self._read_flavors(self._instance())
            except Exception as error:  # noqa: BLE001 - it is tried again in an hour, and "check" shows the problem
                self.context.logger.info("The flavors of GROBID could not be read: %s", error)
            finally:
                self._reading.release()

        self._read_at = time.monotonic()
        threading.Thread(target=read, daemon=True, name="grobid-flavors").start()

    def _notice_change(self) -> None:
        self.context.emit(ExtractorsChanged())
        if self._found().address != self._address():
            self._read_soon()

    def _check(self) -> str:
        instance = self._instance()
        version = instance.version()
        message = f"The server answers. It has version {version} of GROBID."
        try:
            flavors = self._read_flavors(instance)
        except ServiceUnavailable:
            flavors = []
        if not flavors:
            return f"{message} Its web page names no flavors with references. You can add them by hand."
        return f"{message} Flavors with references: {', '.join(entry.values['flavor'] for entry in flavors)}."


def _address(text: str) -> str:
    """Without a slash or the beginning of the interface at the end."""
    return text.strip().rstrip("/").removesuffix("/api").rstrip("/")


def _validate(values: Mapping[str, JsonValue]) -> None:
    address = str(values["address"]).strip()
    if address and not address.startswith(("http://", "https://")):
        raise InvalidRequest("The address must begin with http:// or https://")
    for entry in entries_of(FLAVORS, values[FLAVORS.id]):
        if any(letter.isspace() for letter in entry.values["flavor"]):
            raise InvalidRequest("The name of a flavor contains no spaces")


def _converted(reference: Reference) -> ExtractedReference:
    creators = [Creator(role=each.role, family=each.family, given=each.given) for each in reference.people]
    item = ItemChange(type=reference.type, fields=reference.fields, creators=creators)
    return ExtractedReference(item=item, text=reference.text, place=reference.number)
