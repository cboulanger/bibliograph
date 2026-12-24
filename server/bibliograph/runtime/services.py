"""Implementations of interfaces that plugins provide for each other and for the core."""

from collections.abc import Callable

from bibliograph.settings_store import SettingsStore


class Services:
    """Finds the implementations of an interface."""

    def __init__(self, settings: SettingsStore):
        self._settings = settings
        self._services: dict[type, dict[str, object]] = {}

    def add(self, interface: type, plugin_id: str, service: object) -> Callable[[], None]:
        """Add an implementation and return a function that removes it."""
        if not isinstance(service, interface):
            raise TypeError(f"{type(service).__name__} does not implement {interface.__name__}")
        services = self._services.setdefault(interface, {})
        if plugin_id in services:
            raise ValueError(f"The plugin provides {interface.__name__} twice")
        services[plugin_id] = service

        def remove() -> None:
            services.pop(plugin_id, None)

        return remove

    def all[T](self, interface: type[T]) -> list[tuple[str, T]]:
        """All implementations with the IDs of their plugins, in the order in which the plugins started."""
        services = self._services.get(interface, {})
        return [(plugin_id, service) for plugin_id, service in services.items() if isinstance(service, interface)]

    def one[T](self, interface: type[T]) -> T:
        """The only implementation, or the one of the plugin that the setting `service.<interface>` names.

        Raises:
            LookupError: If there is none, or several and no choice
        """
        services = dict(self.all(interface))
        chosen = self._settings.get(f"service.{interface.__name__}")
        if isinstance(chosen, str) and chosen in services:
            return services[chosen]
        if len(services) != 1:
            raise LookupError(f"{len(services)} plugins provide {interface.__name__}: {', '.join(services) or 'none'}")
        return next(iter(services.values()))
