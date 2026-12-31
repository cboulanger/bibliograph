"""Lets everybody read libraries that were opened, without an account."""

from collections.abc import Collection, Mapping, Sequence
from urllib.parse import urlsplit

from bibliograph.plugin_api import (
    EntryField,
    EntryFunctions,
    EntryList,
    InvalidRequest,
    LibrarySettings,
    LibraryStore,
    LibraryValues,
    PluginContext,
    PluginSettings,
    PublicAccess,
    PublicPage,
    RateLimit,
    Released,
    SettingEntry,
    SettingField,
    TooManyAttempts,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import JsonValue

MINUTE = 60.0

FIELDS = [
    SettingField(
        id="title",
        labels={"en": "Title", "de": "Titel"},
        help={
            "en": 'Shown above the public libraries. If it is empty, it is "Public libraries".',
            "de": "Steht über den öffentlichen Bibliotheken. Ohne Angabe heißt er „Öffentliche Bibliotheken“.",
        },
    ),
    SettingField(
        id="text",
        labels={"en": "Text for visitors", "de": "Text für Besucherinnen und Besucher"},
        kind="long",
        help={
            "en": "Shown while no item is selected, for example whose libraries these are.",
            "de": "Erscheint, solange kein Eintrag ausgewählt ist, etwa wessen Bibliotheken das sind.",
        },
    ),
    SettingField(
        id="plugins",
        labels={"en": "Functions for visitors", "de": "Funktionen ohne Konto"},
        kind="list",
        help={
            "en": "Visitors can only read with them. What a function needs is switched on with it. Other plugins do not work without an account.",
            "de": "Ohne Konto kann man damit nur lesen. Was eine Funktion braucht, wird mit ihr eingeschaltet. Andere Plugins arbeiten nicht ohne Konto.",
        },
        entries=EntryList(fields=[EntryField(id="name", labels={"en": "Name"}, required=True)]),
    ),
    SettingField(
        id="login",
        labels={"en": 'Show "Log in"', "de": "„Anmelden“ anzeigen"},
        kind="boolean",
        default=True,
        help={
            "en": "Without it, members log in on the page with #login at the end of the address.",
            "de": "Sonst melden sich Mitglieder auf der Seite mit #login am Ende der Adresse an.",
        },
    ),
    SettingField(
        id="imprint",
        labels={"en": "Address of the imprint", "de": "Adresse des Impressums"},
        help={
            "en": "A page on your website. Many countries require one for public offers.",
            "de": "Eine Seite Ihrer Website. In vielen Ländern ist sie für öffentliche Angebote Pflicht.",
        },
    ),
    SettingField(
        id="privacy",
        labels={"en": "Address of the privacy policy", "de": "Adresse der Datenschutzerklärung"},
    ),
    SettingField(
        id="requests",
        labels={
            "en": "Requests per minute from the same network address",
            "de": "Anfragen pro Minute von derselben Netzwerkadresse",
        },
        help={
            "en": "Against programs that copy everything. The computers of an institution often share one address.",
            "de": "Gegen Programme, die alles kopieren. Die Computer einer Einrichtung haben oft dieselbe Adresse.",
        },
        kind="number",
        default=600,
        minimum=30,
        maximum=100_000,
    ),
    SettingField(
        id="work",
        labels={
            "en": "Citations and exports per minute from the same network address",
            "de": "Zitate und Exporte pro Minute von derselben Netzwerkadresse",
        },
        kind="number",
        default=60,
        minimum=1,
        maximum=100_000,
    ),
]

OPEN, NOTES, FILES = "open", "notes", "files"

LIBRARY_FIELDS = [
    SettingField(
        id=OPEN,
        labels={"en": "Open to everybody", "de": "Für alle öffnen"},
        kind="boolean",
        default=False,
        help={
            "en": "Everybody who can reach this server can read, cite and export the items and see the folders and tags, without an account. The trash stays closed.",
            "de": "Alle, die diesen Server erreichen, können ohne Konto die Einträge lesen, zitieren und exportieren und die Ordner und Schlagwörter sehen. Der Papierkorb bleibt geschlossen.",
        },
    ),
    SettingField(
        id=NOTES,
        labels={"en": "Show notes", "de": "Notizen zeigen"},
        kind="boolean",
        default=False,
        help={
            "en": "Also in exported files. Without it, only members see that there are notes.",
            "de": "Auch in exportierten Dateien. Sonst sehen nur Mitglieder, dass es Notizen gibt.",
        },
    ),
    SettingField(
        id=FILES,
        labels={"en": "Offer attached files", "de": "Angehängte Dateien anbieten"},
        kind="boolean",
        default=False,
        help={
            "en": "Only if you may publish all of them. PDF files of articles usually belong to a publisher.",
            "de": "Nur, wenn Sie alle veröffentlichen dürfen. PDF-Dateien von Artikeln gehören meist einem Verlag.",
        },
    ),
]


class OpenLibraries(PublicAccess):
    """What the settings say."""

    def __init__(self, context: PluginContext, settings: PluginSettings):
        self._context = context
        self._settings = settings
        self._requests = RateLimit(MINUTE)
        self._work = RateLimit(MINUTE)

    def page(self) -> PublicPage:
        """Title, text and addresses."""
        return PublicPage(
            title=self._settings.text("title"),
            text=self._settings.text("text"),
            imprint=self._settings.text("imprint"),
            privacy=self._settings.text("privacy"),
            offers_login=self._settings.flag("login"),
        )

    def libraries(self) -> Mapping[str, Released]:
        """Those that were opened."""
        store = self._context.library_settings
        if not (libraries := store.libraries_with(OPEN, True)):
            return {}
        notes, files = store.libraries_with(NOTES, True), store.libraries_with(FILES, True)
        return {library: Released(notes=library in notes, files=library in files) for library in libraries}

    def plugins(self) -> Collection[str]:
        """Those with a tick."""
        return [entry.id for entry in self._settings.entries("plugins") if entry.enabled]

    def count(self, client: str, *, is_work: bool) -> None:
        """Refuse what is too much."""
        if not self._requests.count(client, self._settings.number("requests")) or (
            is_work and not self._work.count(client, self._settings.number("work"))
        ):
            raise TooManyAttempts("There were too many requests from your network, please try again in a minute")


class Plugin(BasePlugin):
    """The server side of the plugin."""

    def __init__(self, context: PluginContext):
        super().__init__(context)
        self._settings = PluginSettings(
            context.plugin_id,
            context.settings,
            FIELDS,
            validate=_check_addresses,
            entry_functions={"plugins": EntryFunctions(known=self._choices)},
        )

    @provides(PluginSettings)
    def plugin_settings(self) -> PluginSettings:
        """What visitors see, and what they can do."""
        return self._settings

    @provides(LibrarySettings)
    def library_settings(self) -> LibrarySettings:
        """Which libraries are open. Their managers decide about it too."""
        return LibrarySettings(
            self.context.plugin_id,
            self.context.library_settings,
            LIBRARY_FIELDS,
            for_managers=True,
            validate=self._check_library,
        )

    @provides(PublicAccess)
    def public_access(self) -> PublicAccess:
        """Lets visitors in."""
        return OpenLibraries(self.context, self._settings)

    def _choices(self) -> Sequence[SettingEntry]:
        return [
            SettingEntry(id=plugin.id, values={"name": plugin.name}, enabled=plugin.is_on)
            for plugin in self.context.visitor_plugins()
            if not plugin.is_always_on
        ]

    def _check_library(self, present: LibraryValues, values: Mapping[str, JsonValue]) -> None:
        if not values.get(OPEN):
            return
        library = self.context.libraries.get(present.library_id)
        if library.admin_only:
            raise InvalidRequest("Only administrators can open this library, so it cannot be public")
        if not self.context.service(LibraryStore).open(library.id, None).can_read_all():
            raise InvalidRequest(
                "Bibliograph has no copy of this library, so every visitor would send requests to the other system. Change its settings so that a copy is kept"
            )


def _check_addresses(values: Mapping[str, JsonValue]) -> None:
    for name in ("imprint", "privacy"):
        address = str(values.get(name) or "").strip()
        if address and (urlsplit(address).scheme not in ("http", "https") or not urlsplit(address).netloc):
            raise InvalidRequest(f"This is not the address of a page: {address}")
