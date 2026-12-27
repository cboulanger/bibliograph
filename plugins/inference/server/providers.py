"""The providers of all installed connectors, with their settings and keys, and the models that a user may use."""

import logging
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial

from bibliograph.plugin_api import (
    BibliographError,
    PluginContext,
    PluginSettings,
    SecretScope,
    SecretService,
    ServiceUnavailable,
    SettingField,
    SettingOption,
    User,
)
from inference_kit import (
    Connector,
    Host,
    KeyRequiredError,
    LLMModel,
    LLMProvider,
    LLMProviderError,
    MeteredProvider,
    ProviderNotAvailableError,
    Recorder,
    Setting,
    Value,
    installed_connectors,
    matches_any,
    may_use_model,
    model_id,
    model_name,
    passes_filter,
    provider_for_user,
)

REMEMBERED = 600.0
"""Seconds until a provider is asked again for its models"""
SHARED = ".shared"
"""End of the ID of a service with the key for everybody"""
ENABLED = "enabled"


@dataclass(frozen=True)
class UsableModel:
    """A model that a user may use."""

    id: str
    """ID of the provider, a slash and the ID within the provider"""
    name: str
    free: bool
    provider: MeteredProvider
    """Bound to the user"""
    model: LLMModel


@dataclass(frozen=True)
class Problem:
    """Why the models of a provider are missing."""

    provider: str
    message: str
    needs_key: bool


def message_of(error: Exception, provider: str, logger: logging.Logger) -> str:
    """What to tell users about an error of a provider. Addresses and keys can be in the texts of other errors."""
    if isinstance(error, LLMProviderError):
        return str(error)
    logger.warning("%s failed with %s", provider, type(error).__name__)
    return f"{provider} cannot be reached, or does not answer as expected"


def field_of(setting: Setting, field_id: str, prefix: str = "") -> SettingField:
    """A setting of a connector as a field of a form."""
    return SettingField(
        id=field_id,
        labels={language: prefix + text for language, text in setting.labels.items()},
        kind="long" if setting.kind == "list" else setting.kind,
        default=setting.default,
        help=dict(setting.help),
        options=[SettingOption(value=value, labels=dict(labels)) for value, labels in setting.options.items()],
    )


def lines(text: str) -> list[str]:
    """The lines of a text that are not empty."""
    return [line.strip() for line in text.splitlines() if line.strip()]


class Providers:
    """Knows the connectors, and asks them for providers at each use, so that all changes apply at once."""

    def __init__(self, context: PluginContext, changed: Callable[[], None], record: Recorder):
        """
        Args:
            context: That of the plugin
            changed: Called after a change of the settings
            record: Stores the usage
        """
        self.connectors: Sequence[Connector] = list(installed_connectors())
        self._context = context
        self._record = record
        self._registered: set[str] = set()
        self._models: dict[tuple[str, str], tuple[float, list[LLMModel]]] = {}
        self._lock = threading.Lock()

        def settings_changed() -> None:
            self.refresh()
            changed()

        self.settings = PluginSettings(
            context.plugin_id, context.settings, self._fields(), changed=settings_changed, check=self._check
        )
        self.refresh()

    # Settings and keys

    def _fields(self) -> list[SettingField]:
        fields = []
        for connector in self.connectors:
            labels = {"en": f"Use {connector.label}", "de": f"{connector.label} verwenden"}
            fields.append(SettingField(id=f"{connector.id}.{ENABLED}", labels=labels, kind="boolean", default=True))
            for setting in connector.settings:
                fields.append(field_of(setting, f"{connector.id}.{setting.id}", f"{connector.label}: "))
        parts = {
            "en": "Parts of names, one in each line, such as “flash”.",
            "de": "Teile von Namen, einer in jeder Zeile, etwa „flash“.",
        }
        return [
            *fields,
            SettingField(
                id="only",
                labels={"en": "Only these models", "de": "Nur diese Modelle"},
                kind="long",
                help={
                    "en": f"{parts['en']} Applies to the key for everybody. Empty: all models.",
                    "de": f"{parts['de']} Gilt für den Schlüssel für alle. Leer: alle Modelle.",
                },
            ),
            SettingField(
                id="without",
                labels={"en": "Not these models", "de": "Diese Modelle nicht"},
                kind="long",
                help=parts,
            ),
            SettingField(
                id="free",
                labels={"en": "For all users", "de": "Für alle Benutzer"},
                kind="long",
                help={
                    "en": f"{parts['en']} With the key for everybody, users who are not administrators may use only these models, the default and those that cost nothing.",
                    "de": f"{parts['de']} Mit dem Schlüssel für alle dürfen Benutzer, die keine Administratoren sind, nur diese Modelle, das Standardmodell und kostenlose verwenden.",
                },
            ),
        ]

    def host(self, connector: Connector) -> Host:
        """What a connector gets from Bibliograph."""
        directory = self._context.directory / connector.id
        directory.mkdir(exist_ok=True)
        return Host(partial(self._setting, connector.id), self._shared_key, directory)

    def _setting(self, connector_id: str, setting_id: str) -> Value:
        value = self.settings.values()[f"{connector_id}.{setting_id}"]
        assert isinstance(value, str | bool | int)
        return value

    def _shared_key(self, service: str) -> str | None:
        # A service has none if only users can store a key
        return self._context.secrets.find(service + SHARED, None) if service + SHARED in self._registered else None

    def _user_key(self, user: User, service: str) -> str | None:
        return self._context.secrets.find(service, user) if service in self._registered else None

    def _enabled(self) -> list[Connector]:
        return [each for each in self.connectors if self.settings.flag(f"{each.id}.{ENABLED}")]

    def refresh(self) -> None:
        """Offer the keys that the connectors need now, and ask for all models again."""
        wanted: dict[str, SecretService] = {}
        for connector in self._enabled():
            for key in connector.keys(self.host(connector)):
                labels = {"en": key.label}
                if key.scope != "shared":
                    text = {
                        "en": "Your own key for language models.",
                        "de": "Ihr eigener Schlüssel für Sprachmodelle.",
                    }
                    wanted[key.id] = SecretService(key.id, labels, description=text, help_url=key.url)
                if key.scope != "user":
                    text = {
                        "en": "Optional. The key for users without one of their own.",
                        "de": "Optional. Der Schlüssel für Benutzer ohne eigenen.",
                    }
                    wanted[key.id + SHARED] = SecretService(
                        key.id + SHARED, labels, SecretScope.INSTALLATION, text, key.url
                    )
        with self._lock:
            for service_id in self._registered - wanted.keys():
                self._context.secrets.unregister(service_id)
            for service_id in wanted.keys() - self._registered:
                self._context.secrets.register(wanted[service_id])
            self._registered = set(wanted)
            self._models.clear()

    def forget_keys(self, service: str) -> None:
        """Delete all keys of a service that was removed."""
        for service_id in (service, service + SHARED):
            self._context.secrets.forget(service_id)

    # Models

    def _for_user(self, registered: LLMProvider, user: User) -> MeteredProvider:
        return provider_for_user(registered, user.id, partial(self._user_key, user), self._record)

    def _registered_providers(self) -> list[LLMProvider]:
        return [provider for each in self._enabled() for provider in each.providers(self.host(each))]

    def _models_of(self, provider: MeteredProvider, user: User) -> list[LLMModel]:
        key = (provider.id, user.id if provider.uses_user_key else "")
        known = self._models.get(key)
        if known and known[0] > time.monotonic():
            return known[1]
        models = provider.list_models()
        with self._lock:
            self._models[key] = (time.monotonic() + REMEMBERED, models)
        return models

    def _usable(self, provider: MeteredProvider, user: User, default: str) -> list[UsableModel]:
        only, without, free = (lines(self.settings.text(field)) for field in ("only", "without", "free"))

        def allowed(name: str) -> bool:
            return (not only or matches_any([name], only)) and not matches_any([name], without)

        def is_free(provider: LLMProvider, model: LLMModel) -> bool:
            return model["free"] or matches_any([model_name(provider, model)], free)

        return [
            UsableModel(model_id(provider, model), model_name(provider, model), model["free"], provider, model)
            for model in self._models_of(provider, user)
            if passes_filter(provider, model, allowed)
            and may_use_model(
                provider,
                model,
                administrator=user.is_admin,
                is_free=is_free,
                is_default=lambda provider_id, name: f"{provider_id}/{name}" == default,
            )
        ]

    def usable(self, user: User, default: str) -> tuple[list[UsableModel], list[Problem]]:
        """All models that a user may use, and why others are missing."""

        def ask(registered: LLMProvider) -> tuple[list[UsableModel], list[Problem]]:
            try:
                return self._usable(self._for_user(registered, user), user, default), []
            except ProviderNotAvailableError:
                return [], []
            except KeyRequiredError as error:
                return [], [Problem(registered.label, str(error), needs_key=True)]
            except BibliographError as error:
                return [], [Problem(registered.label, error.message, needs_key=False)]
            except Exception as error:  # noqa: BLE001 - each provider has errors of its own, and must not hide the others
                text = message_of(error, registered.label, self._context.logger)
                return [], [Problem(registered.label, text, needs_key=False)]

        with ThreadPoolExecutor(max_workers=8) as pool:
            answers = list(pool.map(ask, self._registered_providers()))
        models = [model for found, _ in answers for model in found]
        return sorted(models, key=lambda model: model.name.casefold()), [each for _, bad in answers for each in bad]

    def find(self, wanted: str, user: User, default: str) -> UsableModel | None:
        """A model by its ID, or None if the user cannot use it.

        Raises:
            SecretRequired: If a key is missing
            ServiceUnavailable: If the provider does not answer
        """
        provider_id = wanted.partition("/")[0]
        for registered in self._registered_providers():
            if registered.id != provider_id:
                continue
            try:
                models = self._usable(self._for_user(registered, user), user, default)
            except ProviderNotAvailableError:
                return None
            except KeyRequiredError as error:
                # The client asks the user for the key that they can store
                service = error.service if error.service in self._registered else error.service + SHARED
                self._context.secrets.get(service, user)
                raise ServiceUnavailable(str(error)) from error
            except BibliographError:
                raise
            except Exception as error:  # noqa: BLE001 - as above
                raise ServiceUnavailable(message_of(error, registered.label, self._context.logger)) from None
            return next((model for model in models if model.id == wanted), None)
        return None

    def _check(self) -> str:
        """Ask all providers with a key for everybody for their models."""
        self.refresh()
        report = []
        for registered in self._registered_providers():
            if registered.has_shared_key():
                try:
                    report.append(f"{registered.label}: {len(registered.list_models())} models.")
                except Exception as error:  # noqa: BLE001 - as above
                    report.append(message_of(error, registered.label, self._context.logger) + ".")
            else:
                report.append(f"{registered.label}: no key for everybody. Users need one of their own.")
        return "\n".join(report) or "No provider is switched on."
