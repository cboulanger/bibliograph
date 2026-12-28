"""Language models of several providers for other plugins, see `Inference`.

The providers come from packages that Bibliograph shares with PDF-TEI-Editor. They announce themselves, so nothing here
names one of them.
"""

import asyncio
import sqlite3
import tempfile
from pathlib import Path

from bibliograph.plugin_api import (
    Access,
    ClientEvent,
    CurrentUser,
    File,
    Forbidden,
    Inference,
    InvalidRequest,
    LanguageModel,
    LibrarySettings,
    ModelsChanged,
    NotFound,
    Permission,
    PluginSettings,
    ServiceUnavailable,
    SettingField,
    User,
    delete,
    get,
    migration,
    post,
    provides,
    put,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from inference_kit import (
    InvalidEntryError,
    ListConnector,
    UnusableResponseError,
    Value,
    extract_json_list,
    inference_context,
)
from pydantic import BaseModel, Field, JsonValue

from .providers import Providers, UsableModel, field_of, message_of
from .usage import UsageRow, UsageStore, create_table

DEFAULT = "default_model"
ALLOWED = "allowed"


class InferenceChanged(ClientEvent, name="inference.changed"):
    """The models, or the libraries that they may be used for, can be different now."""

    def visible_to(self, user: User, access: Access) -> bool:
        return True


class ModelInfo(BaseModel):
    """A model that the user may use."""

    id: str
    name: str
    free: bool
    own_key: bool
    """Whether it runs on a key of the user"""


class ProblemInfo(BaseModel):
    """Why the models of a provider are missing."""

    provider: str
    message: str
    needs_key: bool


class Models(BaseModel):
    """What the user can choose."""

    models: list[ModelInfo]
    problems: list[ProblemInfo]
    chosen: str | None
    """ID of the model that the user has chosen. Null: the default"""
    default: str | None
    """ID of the model for users who have not chosen one"""


class Choice(BaseModel):
    """A model, or null for none."""

    model: str | None = Field(max_length=500)


class EntryInfo(BaseModel):
    """A service that an administrator has added."""

    id: str
    label: str
    address: str


class ServiceList(BaseModel):
    """A kind of services that administrators can add themselves."""

    id: str
    label: str
    fields: list[SettingField]
    entries: list[EntryInfo]


class NewEntry(BaseModel):
    """The values of the fields."""

    values: dict[str, bool | int | str]


class Allowed(BaseModel):
    """Whether language models may be used for a library."""

    allowed: bool


class BoundModel(LanguageModel):
    """A model for one user and one purpose."""

    def __init__(self, used: UsableModel, purpose: str, plugin: "Plugin"):
        self.label = used.name
        self._used = used
        self._purpose = purpose
        self._plugin = plugin

    @property
    def reads_pdf(self) -> bool:
        return self._used.provider.supports_pdf_input(self._used.model["id"])

    def ask(self, instructions: str, text: str, pdf: bytes | None = None) -> str:
        provider, model = self._used.provider, self._used.model["id"]
        try:
            with inference_context(feature=self._purpose):
                if pdf is None:
                    return asyncio.run(provider.chat_completion(model, instructions, text))
                with tempfile.TemporaryDirectory() as directory:
                    file = Path(directory) / "document.pdf"
                    file.write_bytes(pdf)
                    return asyncio.run(provider.chat_completion_with_pdf(model, instructions, text, str(file)))
        except Exception as error:  # noqa: BLE001 - each provider has errors of its own
            # Without the cause: the job queue logs it, and its text can contain an address or a key
            raise ServiceUnavailable(message_of(error, provider.label, self._plugin.context.logger)) from None

    def ask_for_list(self, instructions: str, text: str, pdf: bytes | None = None) -> list[dict[str, JsonValue]]:
        answer = self.ask(instructions, text, pdf)
        try:
            entries = extract_json_list(answer, self._purpose)
        except UnusableResponseError as error:
            raise ServiceUnavailable(f"The answer of {self.label} cannot be read. Please try again") from error
        return [entry for entry in entries if isinstance(entry, dict)]


class OwnInference(Inference):
    """What other plugins use."""

    def __init__(self, plugin: "Plugin"):
        self._plugin = plugin

    def is_allowed(self, library_id: str) -> bool:
        return self._plugin.library_settings.of(library_id).flag(ALLOWED)

    def model(self, user: User, library_id: str, purpose: str) -> LanguageModel:
        if not self.is_allowed(library_id):
            raise Forbidden("Language models may not be used for this library. An administrator can allow it")
        return self._plugin.model_for(user, purpose)


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @migration(File.APP, 1)
    def create_tables(self, connection: sqlite3.Connection) -> None:
        """The usage, and the models that users have chosen."""
        create_table(connection)
        connection.execute(
            "CREATE TABLE inference_choices (user TEXT PRIMARY KEY REFERENCES users ON DELETE CASCADE, model TEXT NOT NULL)"
        )

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """The settings of all connectors, and who may use what."""
        self._usage = UsageStore(self.context.database)
        self._providers = Providers(self.context, self._announce, self._usage.add)
        return self._providers.settings

    @provides(LibrarySettings)
    def permission_of_libraries(self) -> LibrarySettings:
        """Nothing is sent for a library unless an administrator allows it."""
        allowed = SettingField(
            id=ALLOWED,
            labels={
                "en": "Language models may be used for this library",
                "de": "Sprachmodelle dürfen für diese Bibliothek verwendet werden",
            },
            kind="boolean",
            default=False,
            help={
                "en": "Functions that use them send content to the provider of the chosen model.",
                "de": "Funktionen, die sie verwenden, schicken Inhalte an den Anbieter des gewählten Modells.",
            },
        )
        self.library_settings = LibrarySettings(
            self.context.plugin_id, self.context.library_settings, [allowed], changed=lambda _: self._announce()
        )
        return self.library_settings

    @provides(Inference)
    def inference(self) -> Inference:
        """For other plugins."""
        return OwnInference(self)

    def _announce(self) -> None:
        self.context.emit(InferenceChanged())
        self.context.emit(ModelsChanged())

    # Choice of a model

    def _default(self) -> str:
        return str(self.context.settings.get(DEFAULT) or "")

    def _chosen(self, user: User) -> str:
        with self.context.database.read() as connection:
            row = connection.execute("SELECT model FROM inference_choices WHERE user = ?", (user.id,)).fetchone()
        return str(row["model"]) if row else ""

    def model_for(self, user: User, purpose: str) -> LanguageModel:
        """The model that a user has chosen, or the default, see `Inference.model`."""
        wanted = self._chosen(user) or self._default()
        if not wanted:
            raise InvalidRequest("Please choose a language model in the settings first")
        used = self._providers.find(wanted, user, self._default())
        if used is None:
            raise InvalidRequest(f"You cannot use the language model '{wanted}'. Please choose another in the settings")
        return BoundModel(used, purpose, self)

    @get("/models")
    def list_models(self, user: CurrentUser) -> Models:
        """The models that the user may use. Asks all providers, which can take some seconds."""
        default = self._default()
        models, problems = self._providers.usable(user, default)
        return Models(
            models=[
                ModelInfo(id=each.id, name=each.name, free=each.free, own_key=each.provider.uses_user_key)
                for each in models
            ],
            problems=[ProblemInfo(**vars(each)) for each in problems],
            chosen=self._chosen(user) or None,
            default=default or None,
        )

    def _require_usable(self, model: str, user: User) -> None:
        if self._providers.find(model, user, self._default()) is None:
            raise InvalidRequest(f"You cannot use the language model '{model}'")

    @put("/choice", status_code=204)
    def choose_model(self, choice: Choice, user: CurrentUser) -> None:
        """Choose a model for oneself. Null: the default."""
        if choice.model:
            self._require_usable(choice.model, user)
        with self.context.database.write() as connection:
            connection.execute("DELETE FROM inference_choices WHERE user = ?", (user.id,))
            if choice.model:
                connection.execute("INSERT INTO inference_choices VALUES (?, ?)", (user.id, choice.model))

    @put("/default", Permission.ADMIN, status_code=204)
    def choose_default(self, choice: Choice, user: CurrentUser) -> None:
        """Choose the model for all users who have not chosen one. They may use it even if it costs something."""
        if choice.model:
            self._require_usable(choice.model, user)
        self.context.settings.set(DEFAULT, choice.model or "")
        self._announce()

    @get("/libraries/{library}/permission", Permission.VIEW)
    def get_permission(self, library: str) -> Allowed:
        """Whether language models may be used for a library."""
        return Allowed(allowed=self.library_settings.of(library).flag(ALLOWED))

    # Usage

    @get("/usage")
    def get_usage(self, user: CurrentUser, days: int = 30, everybody: bool = False) -> list[UsageRow]:
        """Calls and tokens by user, provider and model. Only administrators can see those of everybody."""
        if everybody and not user.is_admin:
            raise Forbidden("Only administrators can see the usage of others")
        if not 1 <= days <= 730:
            raise InvalidRequest("The usage is known for two years")
        names = {account.user.id: account.user.name for account in self.context.access.accounts()}
        return self._usage.summary(days, None if everybody else user.id, names)

    # Services that administrators add

    def _list(self, connector_id: str) -> ListConnector:
        for connector in self._providers.connectors:
            if connector.id == connector_id and isinstance(connector, ListConnector):
                return connector
        raise NotFound(f"There is no list '{connector_id}'")

    @get("/services", Permission.ADMIN)
    def list_services(self) -> list[ServiceList]:
        """The services that administrators have added, and what they enter for a new one."""
        return [
            ServiceList(
                id=each.id,
                label=each.label,
                fields=[field_of(field, field.id) for field in each.fields],
                entries=[
                    EntryInfo(id=entry.id, label=entry.label, address=str(entry.values.get("address", "")))
                    for entry in each.entries(self._providers.host(each))
                ],
            )
            for each in self._providers.connectors
            if isinstance(each, ListConnector)
        ]

    @post("/services/{connector}", Permission.ADMIN, status_code=204)
    def add_service(self, connector: str, new: NewEntry) -> None:
        """Add a service, for example a server of the institution."""
        values: dict[str, Value] = {**new.values}
        used = self._list(connector)
        try:
            used.add(self._providers.host(used), values)
        except InvalidEntryError as error:
            raise InvalidRequest(error.texts["en"]) from error
        self._providers.refresh()
        self._announce()

    @delete("/services/{connector}/{entry}", Permission.ADMIN, status_code=204)
    def remove_service(self, connector: str, entry: str) -> None:
        """Remove a service, and the keys that anybody has stored for it."""
        used = self._list(connector)
        host = self._providers.host(used)
        before = {key.id for key in used.keys(host)}
        if not used.remove(host, entry):
            raise NotFound(f"There is no service '{entry}'")
        for service in before - {key.id for key in used.keys(host)}:
            self._providers.forget_keys(service)
        self._providers.refresh()
        self._announce()
