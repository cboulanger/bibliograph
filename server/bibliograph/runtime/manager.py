"""Finds, starts and stops plugins."""

import asyncio
import importlib.util
import inspect
import logging
import sys
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from functools import partial
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends

from bibliograph.database import Migration
from bibliograph.errors import Conflict, NotFound
from bibliograph.runtime.annotations import (
    File,
    JobType,
    Listener,
    MigrationStep,
    Provider,
    Route,
    Starter,
    annotations,
)
from bibliograph.runtime.manifest import FILE_NAME, README, Manifest, ManifestError, read_manifest
from bibliograph.runtime.packages import PythonPackage, check_packages, describe_unmet
from bibliograph.runtime.plugin import Plugin, PluginContext

if TYPE_CHECKING:
    from bibliograph.core import Core

logger = logging.getLogger(__name__)

PACKAGE = "bibliograph_plugins"
"""Python package that contains the server modules of all plugins"""


class Status(StrEnum):
    """What a plugin is doing."""

    RUNNING = "running"
    STOPPED = "stopped"
    BLOCKED = "blocked"
    """Switched on, but a plugin that it needs does not run"""
    FAILED = "failed"


@dataclass
class Entry:
    """A plugin that was found."""

    directory: Path
    manifest: Manifest | None
    status: Status = Status.STOPPED
    error: str = ""
    context: PluginContext | None = None
    migrations: list[tuple[File, Migration]] = field(default_factory=list)

    @property
    def id(self) -> str:
        """ID of the plugin, which is also the name of the directory."""
        return self.directory.name

    @property
    def needs(self) -> list[str]:
        """The plugins that have to run too."""
        if self.manifest is None:
            return []
        return self.manifest.dependencies.required + self.manifest.dependencies.late

    @property
    def python_packages(self) -> list[PythonPackage]:
        """The Python packages that the plugin needs, compared with those that are installed now."""
        return check_packages(self.manifest.packages.python) if self.manifest else []

    @property
    def is_running(self) -> bool:
        """Whether the plugin works now."""
        return self.status is Status.RUNNING

    @property
    def readme(self) -> Path | None:
        """The file that explains the plugin, if there is one."""
        file = self.directory / README
        return file if file.is_file() else None

    @property
    def extensions(self) -> list[str]:
        """File names of the client extensions."""
        return sorted(path.name for path in (self.directory / "extensions").glob("*.js"))

    def extension_needs(self, name: str) -> list[str]:
        """The plugins without which a client extension is not loaded, besides those that the plugin itself needs."""
        return self.manifest.extensions.get(name, []) if self.manifest else []


class PluginManager:
    """Keeps the set of running plugins in line with what is installed and switched on."""

    def __init__(self, core: "Core", mount: Callable[[APIRouter], Callable[[], None]]):
        """
        Args:
            core: The application
            mount: Adds routes to the application and returns a function that removes them
        """
        self._core = core
        self._mount = mount
        self._lock = asyncio.Lock()
        self._modules: dict[str, ModuleType] = {}
        self.entries = self._discover(core.settings.plugin_dirs)
        self._required = self._with_needed(
            entry.id for entry in self.entries.values() if entry.manifest is not None and entry.manifest.required
        )

    # What is there

    def running(self) -> list[Entry]:
        """The running plugins; those that others need come first."""
        return [self.entries[plugin_id] for plugin_id in self._order() if self._runs(plugin_id)]

    def get(self, plugin_id: str) -> Entry:
        """A plugin by its ID."""
        entry = self.entries.get(plugin_id)
        if entry is None:
            raise NotFound(f"There is no plugin '{plugin_id}'")
        return entry

    def is_required(self, plugin_id: str) -> bool:
        """Whether a plugin cannot be switched off, because the application or a required plugin needs it."""
        return plugin_id in self._required

    def is_enabled(self, plugin_id: str) -> bool:
        """Whether a plugin is switched on, which does not mean that it runs."""
        manifest = self.get(plugin_id).manifest
        if manifest is None:
            return False
        if self.is_required(plugin_id):
            return True
        with self._core.database.read() as connection:
            row = connection.execute("SELECT enabled FROM plugins WHERE id = ?", (plugin_id,)).fetchone()
        if row is not None:
            return bool(row["enabled"])
        return manifest.enabled or plugin_id in self._core.settings.enabled_plugins

    def with_visitors(self) -> list[Entry]:
        """The running plugins that can work for visitors without an account."""
        return [entry for entry in self.running() if entry.manifest is not None and entry.manifest.visitors is not None]

    def for_visitors(self, chosen: Collection[str]) -> list[Entry]:
        """The running plugins that work for visitors: those that were chosen, those that always do, and what they need."""
        possible = self.with_visitors()
        wanted = self._with_needed(entry.id for entry in possible if entry.id in chosen or self.is_required(entry.id))
        return [entry for entry in possible if entry.id in wanted]

    def migrations(self, file: File) -> list[Migration]:
        """The migrations of all running plugins for a kind of file."""
        return [migration for entry in self.entries.values() for kind, migration in entry.migrations if kind is file]

    # Starting and stopping

    async def set_enabled(self, plugin_id: str, enabled: bool, with_needed: bool = False) -> None:
        """Switch a plugin on or off, and start or stop it together with those that need it.

        Args:
            plugin_id: ID of the plugin
            enabled: Whether it is on
            with_needed: Whether to switch on all plugins that it needs, directly or through others. Otherwise it waits for them
        """
        manifest = self.get(plugin_id).manifest
        if manifest is None:
            raise Conflict("The plugin has no valid manifest")
        if self.is_required(plugin_id) and not enabled:
            raise Conflict(f"'{manifest.name}' is required and cannot be switched off")
        # What is required is on anyway, and what has no valid manifest cannot be switched on
        needed = self._with_needed([plugin_id]) - self._required if enabled and with_needed else set()
        changed = {plugin_id} | {name for name in needed if self.entries[name].manifest is not None}
        with self._core.database.write() as connection:
            connection.executemany(
                "INSERT INTO plugins VALUES (?, ?) ON CONFLICT (id) DO UPDATE SET enabled = excluded.enabled",
                [(name, enabled) for name in sorted(changed)],
            )
        for name in changed:
            if self.entries[name].status is Status.FAILED:
                self._set(name, Status.STOPPED)  # Try again
        await self.update()

    async def update(self) -> None:
        """Start and stop plugins until exactly those run that are switched on and have what they need."""
        async with self._lock:
            enabled = {plugin_id for plugin_id in self.entries if self.is_enabled(plugin_id)}
            wanted = self._startable(enabled)
            await self._stop_all(plugin_id for plugin_id in self.entries if plugin_id not in wanted)
            for plugin_id in self._order():
                # A plugin that has failed in this loop takes away what others need
                if plugin_id in self._startable(enabled) and not self._runs(plugin_id):
                    await self._start(self.entries[plugin_id])
            wanted = self._startable(enabled)
            await self._stop_all(plugin_id for plugin_id in self.entries if plugin_id not in wanted)
            for plugin_id, entry in self.entries.items():
                if entry.status in (Status.STOPPED, Status.BLOCKED):
                    blocked = plugin_id in enabled
                    self._set(plugin_id, Status.BLOCKED if blocked else Status.STOPPED)
                    if blocked:
                        entry.error = f"Needs {', '.join(name for name in entry.needs if name not in wanted)}"

    async def stop(self) -> None:
        """Stop all plugins, because the application ends."""
        async with self._lock:
            await self._stop_all(list(self.entries))

    async def _start(self, entry: Entry) -> None:
        assert entry.manifest is not None
        if unmet := describe_unmet(entry.python_packages):
            logger.error("The plugin '%s' cannot start without these Python packages: %s", entry.id, unmet)
            self._set(entry.id, Status.FAILED, f"These Python packages are needed: {unmet}")
            return
        context = entry.context = PluginContext(self._core, entry.id)
        try:
            await self._connect(entry, context)
        except Exception as error:
            logger.exception("The plugin '%s' cannot start", entry.id)
            await self._close(entry)
            self._set(entry.id, Status.FAILED, f"{type(error).__name__}: {error}")
            return
        self._set(entry.id, Status.RUNNING)
        logger.info("Started the plugin '%s' %s", entry.id, entry.manifest.version)

    async def _connect(self, entry: Entry, context: PluginContext) -> None:
        if not (entry.directory / "server").is_dir():
            return  # A plugin that has only a client
        plugin_class = getattr(self._load(entry), "Plugin", None)
        if not (inspect.isclass(plugin_class) and issubclass(plugin_class, Plugin)):
            raise TypeError("server/__init__.py needs a class 'Plugin' that extends 'bibliograph.plugin_api.Plugin'")
        plugin = plugin_class(context)
        found = [(getattr(plugin, name), name, annotation) for name, annotation in annotations(plugin_class)]

        # First the tables, because everything else may use them
        for method, _, annotation in found:
            if isinstance(annotation, MigrationStep):
                step = Migration(entry.id, annotation.version, method)
                entry.migrations.append((annotation.file, step))
        await asyncio.to_thread(self._core.database.migrate)

        router = APIRouter(prefix=f"/api/v1/plugins/{entry.id}", tags=[entry.id])
        root = APIRouter(tags=[entry.id])
        for method, name, annotation in found:
            match annotation:
                case Listener(event):
                    context.on_stop(self._core.events.subscribe(event, f"{entry.id}.{name}", method))
                case Provider(interface):
                    context.on_stop(self._core.services.add(interface, entry.id, method()))
                case JobType(job_name, params, max_concurrent, resumable):
                    job_type = f"{entry.id}.{job_name}"
                    self._core.jobs.register(job_type, method, params, max_concurrent, resumable)
                    context.on_stop(partial(self._core.jobs.unregister, job_type))
                case Route(http_method, path, permission, options, at_root):
                    (root if at_root else router).add_api_route(
                        path,
                        method,
                        methods=[http_method],
                        operation_id=f"{entry.id}.{name}",
                        dependencies=[Depends(self._core.permission(permission, entry.id))],
                        **options,
                    )
        for method, _, annotation in found:
            if isinstance(annotation, Starter):
                await _call(method)
        # Routes come last, so that no request reaches a plugin that is not ready
        for each in (router, root):
            if each.routes:
                context.on_stop(self._mount(each))

    async def _stop_all(self, plugin_ids: Iterable[str]) -> None:
        stopping = set(plugin_ids)
        for plugin_id in reversed(self._order()):
            if plugin_id in stopping and self._runs(plugin_id):
                await self._close(self.entries[plugin_id])
                self._set(plugin_id, Status.STOPPED)
                logger.info("Stopped the plugin '%s'", plugin_id)

    async def _close(self, entry: Entry) -> None:
        """Undo everything the plugin has registered, in reverse order."""
        if entry.context is not None:
            for undo in entry.context.take_undo():
                try:
                    await _call(undo)
                except Exception:
                    logger.exception("The plugin '%s' did not stop cleanly", entry.id)
        entry.context = None
        entry.migrations = []

    # Order

    def _with_needed(self, plugin_ids: Iterable[str]) -> set[str]:
        """These plugins and all installed ones that they need, directly or through others."""
        found: set[str] = set()
        waiting = list(plugin_ids)
        while waiting:
            plugin_id = waiting.pop()
            if plugin_id in self.entries and plugin_id not in found:
                found.add(plugin_id)
                waiting += self.entries[plugin_id].needs
        return found

    def _startable(self, enabled: set[str]) -> set[str]:
        """The plugins that are switched on, have not failed, and have everything they need."""
        startable = {name for name in enabled if self.entries[name].status is not Status.FAILED}
        while missing := {name for name in startable if not startable.issuperset(self.entries[name].needs)}:
            startable -= missing
        return startable

    def _order(self) -> list[str]:
        """All plugins, each after those that have to start earlier."""
        order: list[str] = []

        def add(plugin_id: str) -> None:
            entry = self.entries.get(plugin_id)
            if entry is None or plugin_id in order:
                return
            if entry.manifest is not None:
                for name in entry.manifest.dependencies.required + entry.manifest.dependencies.optional:
                    add(name)
            order.append(plugin_id)

        for plugin_id in sorted(self.entries):
            add(plugin_id)
        return order

    def _runs(self, plugin_id: str) -> bool:
        return self.entries[plugin_id].status is Status.RUNNING

    def _set(self, plugin_id: str, status: Status, error: str = "") -> None:
        entry = self.entries[plugin_id]
        entry.status = status
        entry.error = error

    # Finding and loading

    def _discover(self, directories: Iterable[Path]) -> dict[str, Entry]:
        entries: dict[str, Entry] = {}
        for directory in directories:
            for file in sorted(directory.glob(f"*/{FILE_NAME}")):
                plugin = file.parent
                if plugin.name in entries:
                    logger.error("Ignored %s, because there is another plugin '%s'", plugin, plugin.name)
                    continue
                try:
                    entries[plugin.name] = Entry(plugin, read_manifest(plugin))
                except ManifestError as error:
                    logger.error("Plugin '%s': %s", plugin.name, error)
                    entries[plugin.name] = Entry(plugin, None, Status.FAILED, str(error))
        for plugin_id, cycle in _cycles(entries).items():
            entries[plugin_id].manifest = None
            entries[plugin_id].status = Status.FAILED
            entries[plugin_id].error = f"Circular dependency: {' → '.join(cycle)}. Use 'late' for one of them"
            logger.error("Plugin '%s': %s", plugin_id, entries[plugin_id].error)
        return entries

    def _load(self, entry: Entry) -> ModuleType:
        """Import `server/` of a plugin as `bibliograph_plugins.<id>`."""
        if entry.id in self._modules:
            return self._modules[entry.id]
        name = f"{PACKAGE}.{entry.id}"
        for loaded in [key for key in sys.modules if key == name or key.startswith(f"{name}.")]:
            del sys.modules[loaded]
        if PACKAGE not in sys.modules:
            package = ModuleType(PACKAGE)
            package.__path__ = []
            sys.modules[PACKAGE] = package
        directory = entry.directory / "server"
        spec = importlib.util.spec_from_file_location(
            name, directory / "__init__.py", submodule_search_locations=[str(directory)]
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            del sys.modules[name]
            raise
        self._modules[entry.id] = module
        return module


async def _call(function: Callable[[], object]) -> None:
    result = function()
    if inspect.isawaitable(result):
        await result


def _cycles(entries: dict[str, Entry]) -> dict[str, list[str]]:
    """The plugins that wait for themselves to start, each with the way back to it."""

    def earlier(plugin_id: str) -> list[str]:
        manifest = entries[plugin_id].manifest if plugin_id in entries else None
        return manifest.dependencies.required + manifest.dependencies.optional if manifest else []

    cycles: dict[str, list[str]] = {}
    for start in entries:
        paths = [[start, name] for name in earlier(start)]
        seen: set[str] = set()
        while paths:
            path = paths.pop()
            if path[-1] == start:
                cycles[start] = path
                break
            if path[-1] not in seen:
                seen.add(path[-1])
                paths += [[*path, name] for name in earlier(path[-1])]
    return cycles
