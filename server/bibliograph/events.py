"""Typed events between plugins, some of which also reach the browsers."""

import asyncio
import inspect
import logging
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict

from bibliograph.access import Access, Right, User
from bibliograph.errors import BibliographError

logger = logging.getLogger(__name__)

KEEP_ALIVE = 15.0
STREAM_LIMIT = 1000


class Event(BaseModel):
    """Something that has happened. Subclasses add typed fields."""

    model_config = ConfigDict(frozen=True)


class ClientEvent(Event, ABC):
    """An event that is also sent to the browsers of all users who may see it.

    The client knows it by the name given in the class statement:

        class NoteAdded(LibraryEvent, name="sample.note_added"): ...
    """

    event_name: ClassVar[str] = ""

    def __init_subclass__(cls, name: str = "", **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls.event_name = name

    @abstractmethod
    def visible_to(self, user: User, access: Access) -> bool:
        """Whether the browser of a user receives the event."""


class LibraryEvent(ClientEvent):
    """An event in one library, sent to the users who can see that library."""

    library: str

    def visible_to(self, user: User, access: Access) -> bool:
        try:
            access.require(user, self.library, Right.VIEW)
        except BibliographError:
            return False
        return True


class UserDeleted(Event):
    """A user was deleted. Plugins delete what they have stored for them."""

    user: str
    """The ID"""


class UserRegistered(Event):
    """Somebody has created an account without an administrator."""

    user: str
    """The ID"""


class SecretChanged(Event):
    """A user has stored, replaced or removed a password or key."""

    service: str
    """The ID with that of the plugin, for example `sample.key`"""
    user: str
    """The ID of the user, also if the secret is one of the installation"""


Handler = Callable[[Any], Awaitable[None] | None]


@dataclass(eq=False)
class _Stream:
    """The connection of one browser tab."""

    user: User
    queue: asyncio.Queue[str] = field(default_factory=lambda: asyncio.Queue(STREAM_LIMIT))
    overflowed: bool = False


class Events:
    """Delivers events. Nobody waits for a handler, and an error in one does not affect the others."""

    def __init__(self, access: Access):
        self._access = access
        self._handlers: dict[type[Event], list[tuple[str, Handler]]] = {}
        self._streams: set[_Stream] = set()
        self._tasks: set[asyncio.Task[None]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._sending = asyncio.Lock()

    def start(self) -> None:
        """Remember the event loop, so that other threads can emit events."""
        self._loop = asyncio.get_running_loop()

    def subscribe(self, event_type: type[Event], label: str, handler: Handler) -> Callable[[], None]:
        """Call the handler for every event of exactly this class.

        Args:
            event_type: The class of the events
            label: Plugin and method, for error messages
            handler: Function or coroutine function. A function runs in a thread, so it may block

        Returns:
            A function that ends the subscription
        """
        entry = (label, handler)
        self._handlers.setdefault(event_type, []).append(entry)
        return lambda: self._handlers[event_type].remove(entry)

    def emit(self, event: Event) -> None:
        """Announce an event and return at once. Can be called from any thread."""
        if isinstance(event, ClientEvent) and not event.event_name:
            raise TypeError(
                f"{type(event).__name__} needs a name: class {type(event).__name__}(…, name='plugin.event')"
            )
        if self._loop is None:
            raise RuntimeError("The application has not started yet")
        self._loop.call_soon_threadsafe(self._dispatch, event)

    async def settled(self) -> None:
        """Wait until all handlers have finished, including those of events that handlers emit. For tests."""
        await asyncio.sleep(0)
        while self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
            await asyncio.sleep(0)

    async def stream(self, user: User, refresh: Callable[[], User | None]) -> AsyncIterator[str]:
        """The events for one browser tab as server-sent events.

        Args:
            user: The user of the session
            refresh: Returns the current state of the user, or None when the session has ended. The stream ends then
        """
        stream = _Stream(user)
        self._streams.add(stream)
        try:
            # Tells the client that no event is missed from now on
            yield 'data: {"type":"core.connected","data":{}}\n\n'
            while not stream.overflowed:
                try:
                    yield await asyncio.wait_for(stream.queue.get(), KEEP_ALIVE)
                except TimeoutError:
                    current = await asyncio.to_thread(refresh)
                    if current is None:
                        return
                    stream.user = current
                    yield ": keep-alive\n\n"
        finally:
            self._streams.discard(stream)

    def _dispatch(self, event: Event) -> None:
        for label, handler in self._handlers.get(type(event), []):
            self._run(self._call(label, handler, event))
        if isinstance(event, ClientEvent) and self._streams:
            self._run(self._send(event))

    def _run(self, work: Awaitable[None]) -> None:
        task = asyncio.ensure_future(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _call(self, label: str, handler: Handler, event: Event) -> None:
        try:
            if inspect.iscoroutinefunction(handler):
                await handler(event)
            else:
                await asyncio.to_thread(handler, event)
        except Exception:
            logger.exception("%s failed to handle %s", label, type(event).__name__)

    async def _send(self, event: ClientEvent) -> None:
        streams = list(self._streams)
        # One after the other, in the order of the events. Otherwise the browser could keep an older state for the last one
        async with self._sending:
            await self._send_to(streams, event)

    async def _send_to(self, streams: list[_Stream], event: ClientEvent) -> None:
        users = {stream.user.id: stream.user for stream in streams}

        def visible() -> set[str]:
            return {user.id for user in users.values() if event.visible_to(user, self._access)}

        try:
            receivers = await asyncio.to_thread(visible)
        except Exception:
            logger.exception("Cannot send %s", event.event_name)
            return
        message = f'data: {{"type":"{event.event_name}","data":{event.model_dump_json()}}}\n\n'
        for stream in streams:
            if stream.user.id in receivers:
                try:
                    stream.queue.put_nowait(message)
                except asyncio.QueueFull:
                    stream.overflowed = True  # The browser does not read; it has to connect again
