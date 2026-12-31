"""Annotations that connect the methods of a plugin to the application.

A method takes part because it is annotated, never because of its name. Wrong annotations raise a `TypeError` when the
class is defined.
"""

import inspect
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, get_type_hints

from fastapi_jobqueue import JobContext
from pydantic import BaseModel

from bibliograph.access import Right
from bibliograph.events import Event

_MARK = "__bibliograph_annotations__"


class Permission(StrEnum):
    """Who may call a route."""

    PUBLIC = "public"
    """Everybody, even without login"""
    USER = "user"
    """Every user who is logged in"""
    ADMIN = "admin"
    """Administrators"""
    VISIT = "visit"
    """Every user who is logged in and, if `PublicAccess` includes the plugin, everybody. With the path parameter `library`,
    everybody who can see this library, also if it is only because it is public. Such a route changes nothing, stores nothing
    and does not send requests to other systems"""
    VIEW = "view"
    """Users who can see the library in the path parameter `library`"""
    EDIT = "edit"
    """Users who can change that library"""
    MANAGE = "manage"
    """Managers of a project with that library"""

    @property
    def library_right(self) -> Right | None:
        """The right to a library, if the permission is about one."""
        return Right[self.name] if self.name in Right.__members__ else None


class File(StrEnum):
    """Database files that plugins can add tables to."""

    APP = "app"
    """The file that is shared by the whole installation"""
    LIBRARY = "library"
    """The file of each library"""


@dataclass(frozen=True)
class Route:
    """A route below `/api/v1/plugins/<id>`."""

    method: str
    path: str
    permission: Permission
    options: dict[str, Any]
    at_root: bool = False
    """The path is that of the whole address"""


@dataclass(frozen=True)
class Listener:
    """Handles events of one class."""

    event: type[Event]


@dataclass(frozen=True)
class Provider:
    """Returns the implementation of an interface."""

    interface: type


@dataclass(frozen=True)
class JobType:
    """Does long-running work."""

    name: str
    params: type[BaseModel] | None
    max_concurrent: int | None
    resumable: bool


@dataclass(frozen=True)
class MigrationStep:
    """Changes the tables of the plugin."""

    file: File
    version: int


@dataclass(frozen=True)
class Starter:
    """Runs when the plugin starts."""


Annotation = Route | Listener | Provider | JobType | MigrationStep | Starter


def _annotate[F: Callable[..., Any]](method: F, annotation: Annotation) -> F:
    if not inspect.isfunction(method):
        raise TypeError("Annotations are for methods")
    method.__dict__.setdefault(_MARK, []).append(annotation)
    return method


def annotations(cls: type) -> Iterator[tuple[str, Annotation]]:
    """All annotated methods of a class with their annotations.

    A subclass inherits annotations. If it overrides the method without annotating it, the inherited ones stay valid.
    """
    names = dict.fromkeys(name for base in reversed(cls.__mro__) for name in vars(base))
    for name in names:
        for base in cls.__mro__:
            found: list[Annotation] | None = getattr(vars(base).get(name), _MARK, None)
            if found:
                yield from ((name, annotation) for annotation in found)
                break


def _route[F: Callable[..., Any]](
    method: str, path: str, permission: Permission, options: dict[str, Any], *, at_root: bool = False
) -> Callable[[F], F]:
    if not path.startswith("/"):
        raise TypeError(f"The path '{path}' has to start with '/'")
    if at_root and (path.startswith(("/api/", "/{")) or path.count("/") < 2):
        raise TypeError(f"The path '{path}' could hide the client or the API")
    for_library = "{library}" in path
    if permission.library_right and not for_library:  # VISIT is 0, because it has a meaning without a library too
        raise TypeError(f"'{path}' needs the path parameter '{{library}}' for the permission '{permission}'")
    if for_library and permission.library_right is None and permission is not Permission.ADMIN:
        raise TypeError(f"'{path}' is about a library and needs the permission VISIT, VIEW, EDIT, MANAGE or ADMIN")
    return lambda function: _annotate(function, Route(method, path, permission, options, at_root))


def get[F: Callable[..., Any]](
    path: str, permission: Permission = Permission.USER, *, at_root: bool = False, **options: Any
) -> Callable[[F], F]:
    """The method answers GET requests.

    Args:
        path: Path below the plugin, for example `/libraries/{library}/notes`
        permission: Who may call it
        at_root: Whether the path is the whole path of the address, without `/api/v1/plugins/<id>`. Only for addresses
            that other systems store, so that they do not change with the version of the API
        options: Further options of FastAPI's `add_api_route`, for example `status_code`
    """
    return _route("GET", path, permission, options, at_root=at_root)


def post[F: Callable[..., Any]](
    path: str, permission: Permission = Permission.USER, **options: Any
) -> Callable[[F], F]:
    """The method answers POST requests, see `get`."""
    return _route("POST", path, permission, options)


def put[F: Callable[..., Any]](path: str, permission: Permission = Permission.USER, **options: Any) -> Callable[[F], F]:
    """The method answers PUT requests, see `get`."""
    return _route("PUT", path, permission, options)


def patch[F: Callable[..., Any]](
    path: str, permission: Permission = Permission.USER, **options: Any
) -> Callable[[F], F]:
    """The method answers PATCH requests, see `get`."""
    return _route("PATCH", path, permission, options)


def delete[F: Callable[..., Any]](
    path: str, permission: Permission = Permission.USER, **options: Any
) -> Callable[[F], F]:
    """The method answers DELETE requests, see `get`."""
    return _route("DELETE", path, permission, options)


def on[F: Callable[..., Any]](event: type[Event]) -> Callable[[F], F]:
    """The method handles events of this class. Its only parameter has to be annotated with the same class."""
    if not (inspect.isclass(event) and issubclass(event, Event)):
        raise TypeError("@on needs a class of events")

    def decorate(function: F) -> F:
        types = _parameter_types(function)
        if types != [event]:
            raise TypeError(f"{function.__qualname__} needs exactly one parameter of the type {event.__name__}")
        return _annotate(function, Listener(event))

    return decorate


def provides[F: Callable[..., Any]](interface: type) -> Callable[[F], F]:
    """The method returns an implementation of the interface. It is called once, when the plugin starts."""
    if not inspect.isclass(interface):
        raise TypeError("@provides needs a class")
    return lambda function: _annotate(function, Provider(interface))


def job[F: Callable[..., Any]](
    name: str, *, max_concurrent: int | None = None, resumable: bool = False
) -> Callable[[F], F]:
    """The method is a coroutine that does the work of a job.

    Its parameters are the `JobContext` and, optionally, a Pydantic model. A plugin starts the job with
    `context.submit_job`.

    Args:
        name: Name within the plugin
        max_concurrent: How many jobs of this type may run at the same time
        resumable: Whether the job starts again after a restart of the server. It has to skip the steps it has saved
    """

    def decorate(function: F) -> F:
        types = _parameter_types(function)
        params = types[1] if len(types) == 2 else None
        if (
            not inspect.iscoroutinefunction(function)
            or not 1 <= len(types) <= 2
            or types[0] is not JobContext
            or (params is not None and not (inspect.isclass(params) and issubclass(params, BaseModel)))
        ):
            raise TypeError(
                f"{function.__qualname__} has to be 'async' with the parameters (JobContext) or (JobContext, model)"
            )
        return _annotate(function, JobType(name, params, max_concurrent, resumable))

    return decorate


def migration[F: Callable[..., Any]](file: File, version: int) -> Callable[[F], F]:
    """The method changes the plugin's tables from the version before to this one.

    It receives a `sqlite3.Connection` in a transaction, so it must not commit or call `executescript`. Versions start
    at 1. Never change a migration that is released.
    """
    if not isinstance(file, File) or version < 1:
        raise TypeError("@migration needs a File and a version from 1")
    return lambda function: _annotate(function, MigrationStep(file, version))


def on_start[F: Callable[..., Any]](function: F) -> F:
    """The method, which may be a coroutine, runs when the plugin starts. Undo its effects with `context.on_stop`."""
    return _annotate(function, Starter())


def _parameter_types(function: Callable[..., Any]) -> list[Any]:
    """The types of all parameters except `self`; None where there is none."""
    hints = get_type_hints(function)
    return [hints.get(name) for name in list(inspect.signature(function).parameters)[1:]]
