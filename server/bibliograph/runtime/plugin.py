"""Base class of plugins, and the context through which they reach the application."""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi_jobqueue import Job
from pydantic import BaseModel

from bibliograph.access import Access, User
from bibliograph.database import Database
from bibliograph.documentation import Documentation
from bibliograph.errors import SecretRequired
from bibliograph.events import Event
from bibliograph.libraries import Libraries
from bibliograph.library_api import Vocabularies
from bibliograph.library_settings import LibrarySettingsStore
from bibliograph.people import KnownPerson, PeopleDirectory, describe_people
from bibliograph.private_predicates import PrivatePredicates, private_predicates
from bibliograph.runtime.manifest import Visitors
from bibliograph.secret_store import SecretService, SecretStore
from bibliograph.settings_store import SettingsStore
from bibliograph.web import WebService

if TYPE_CHECKING:
    from bibliograph.core import Core


class PluginSecrets:
    """The secrets of one plugin. The IDs of services are those within the plugin."""

    def __init__(self, store: SecretStore, plugin_id: str, on_stop: Callable[[Callable[[], None]], None]):
        self._store = store
        self._plugin_id = plugin_id
        self._on_stop = on_stop

    def register(self, service: SecretService) -> None:
        """Announce a service, so that users can store a secret for it."""
        service = replace(service, id=f"{self._plugin_id}.{service.id}")
        self._store.register(service)
        self._on_stop(lambda: self._store.unregister(service.id))

    def unregister(self, service_id: str) -> None:
        """Do not offer a service any more, for example because it is switched off. Its secrets stay stored."""
        self._store.unregister(f"{self._plugin_id}.{service_id}")

    def forget(self, service_id: str) -> None:
        """Remove a service for good, with the secrets of all users. A new service with the same ID starts without any."""
        self._store.forget(f"{self._plugin_id}.{service_id}")

    def get(self, service_id: str, user: User | None) -> str:
        """The secret for a service.

        Raises:
            SecretRequired: If it is not stored. Let it pass: the client asks the user and repeats the request
        """
        return self._store.get(f"{self._plugin_id}.{service_id}", user)

    def set(self, service_id: str, user: User, value: str) -> None:
        """Store or replace the secret of a user, for example after trying it."""
        self._store.set(f"{self._plugin_id}.{service_id}", user, value)

    def delete(self, service_id: str, user: User) -> None:
        """Delete the secret of a user. Nothing happens if there is none."""
        self._store.delete(f"{self._plugin_id}.{service_id}", user)

    def find(self, service_id: str, user: User | None) -> str | None:
        """The secret for a service that also works without one, or None if it is not stored."""
        try:
            return self.get(service_id, user)
        except SecretRequired:
            return None


@dataclass(frozen=True)
class VisitorPlugin:
    """A plugin that can work for visitors without an account."""

    id: str
    name: str
    is_on: bool
    """Whether it does until an administrator decides otherwise"""
    is_always_on: bool


class PluginContext:
    """The only access of a plugin to the application."""

    def __init__(self, core: "Core", plugin_id: str):
        self._core = core
        self._undo: list[Callable[[], Any]] = []
        self.plugin_id = plugin_id
        self.logger = logging.getLogger(f"bibliograph.plugins.{plugin_id}")
        self.access: Access = core.access
        self.libraries: Libraries = core.libraries
        self.database: Database = core.database
        """The file `app.db`. Plugins read and write only tables of their own"""
        self.settings = SettingsStore(core.database, plugin_id)
        self.library_settings = LibrarySettingsStore(core.database, core.secrets, plugin_id)
        """Settings of single libraries, see `LibrarySettings`"""
        self.secrets = PluginSecrets(core.secrets, plugin_id, self.on_stop)

    @property
    def directory(self) -> Path:
        """A directory for files of this plugin, for example a `Database` of its own. It is created on first use."""
        directory = self._core.settings.data_dir / "plugins" / self.plugin_id
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    @property
    def documentation(self) -> Documentation:
        """The version of the application, and the files that explain it."""
        return self._core.documentation

    def web(self, label: str, address: str) -> WebService:
        """A service on the web.

        Args:
            label: Name of the service, for messages
            address: Beginning of all addresses, without a slash at the end
        """
        return WebService(self._core.web, label, address)

    def emit(self, event: Event) -> None:
        """Announce an event and return at once. Can be called from any thread."""
        self._core.events.emit(event)

    def plugin_name(self, plugin_id: str) -> str:
        """The name of a plugin for users, or its ID if there is no such plugin."""
        entry = self._core.plugins.entries.get(plugin_id)
        return entry.manifest.name if entry and entry.manifest else plugin_id

    def visitor_plugins(self) -> list[VisitorPlugin]:
        """The running plugins that can work for visitors without an account."""
        return [
            VisitorPlugin(
                id=entry.id,
                name=entry.manifest.name,
                is_on=entry.manifest.visitors is Visitors.ON,
                is_always_on=self._core.plugins.is_required(entry.id),
            )
            for entry in self._core.plugins.with_visitors()
            if entry.manifest is not None
        ]

    def works_for(self, user: User, plugin_id: str) -> bool:
        """Whether a running plugin works for a user. For visitors, only some do."""
        return not user.is_visitor or plugin_id in self._core.visitor_plugins()

    def services[T](self, interface: type[T]) -> Sequence[T]:
        """The implementations of an interface that the active plugins provide."""
        return [service for _, service in self._core.services.all(interface)]

    def providers[T](self, interface: type[T]) -> Sequence[tuple[str, T]]:
        """The same with the IDs of the plugins, for example to tell administrators where something comes from."""
        return self._core.services.all(interface)

    def service[T](self, interface: type[T]) -> T:
        """The implementation of an interface. If there are several, the settings of the core have to name one."""
        return self._core.services.one(interface)

    def private_predicates(self) -> PrivatePredicates:
        """Which statements must not leave Bibliograph. Ask each time, because administrators can change this."""
        return private_predicates(self.services(Vocabularies))

    def describe_people(self, people: Mapping[str, KnownPerson]) -> dict[str, KnownPerson]:
        """What is known at present about the people in contributions, for all of them, see `recorded_people`."""
        return describe_people(people, self.access, self.services(PeopleDirectory))

    async def submit_job(self, name: str, params: BaseModel | None, user: User) -> Job:
        """Start a job of this plugin. Check the rights of the user before."""
        return await self._core.jobs.submit(f"{self.plugin_id}.{name}", params, user)

    def on_stop(self, undo: Callable[[], Any]) -> None:
        """Call a function or coroutine function when the plugin stops. The last one registered is called first."""
        self._undo.append(undo)

    def take_undo(self) -> list[Callable[[], Any]]:
        """For the runtime: the functions to call now, in order."""
        undo, self._undo = self._undo[::-1], []
        return undo


class Plugin:
    """Base class. Each plugin has a subclass with the name `Plugin` in `server/__init__.py`."""

    def __init__(self, context: PluginContext):
        self.context = context
