import asyncio
import time

import pytest
from bibliograph.access import Right
from bibliograph.plugin_api import Access, ClientEvent, Event, LibraryEvent, User
from bibliograph.testing import RunningApp

from conftest import StartApp


class Ping(Event):
    """An event for the server only."""

    number: int


class LibraryPing(LibraryEvent, name="test.ping"):
    """An event for browsers."""


class SlowPing(ClientEvent, name="test.slow"):
    """An event for which it takes some time to find out who may see it."""

    seconds: float

    def visible_to(self, user: User, access: Access) -> bool:
        time.sleep(self.seconds)
        return True


class Unnamed(LibraryEvent):
    """An event that browsers could not recognize."""


def test_errors_do_not_affect_other_handlers(start_app: StartApp) -> None:
    app = start_app()
    seen: list[int] = []

    def fail(event: Ping) -> None:
        raise ValueError

    async def add(event: Ping) -> None:
        seen.append(event.number)

    app.core.events.subscribe(Ping, "fail", fail)
    end = app.core.events.subscribe(Ping, "add", add)
    app.core.events.emit(Ping(number=1))
    app.settle()
    end()
    app.core.events.emit(Ping(number=2))
    app.settle()
    assert seen == [1]


def test_client_events_need_a_name(start_app: StartApp) -> None:
    with pytest.raises(TypeError, match="needs a name"):
        start_app().core.events.emit(Unnamed(library="a"))


def test_browsers_receive_only_what_the_user_may_see(start_app: StartApp) -> None:
    app = start_app()
    app.add_user("ann", "a", Right.VIEW)
    app.add_user("bob", "b", Right.VIEW)
    received = receive(app, ["ann", "bob"], [LibraryPing(library="a"), LibraryPing(library="b")])
    assert received["ann"] == ['data: {"type":"test.ping","data":{"library":"a"}}\n\n']
    assert received["bob"] == ['data: {"type":"test.ping","data":{"library":"b"}}\n\n']


def test_browsers_receive_events_in_their_order(start_app: StartApp) -> None:
    app = start_app()
    app.add_user("ann")
    received = receive(app, ["ann"], [SlowPing(seconds=seconds) for seconds in (0.1, 0.05, 0)])
    assert [message.partition('"seconds":')[2][:3] for message in received["ann"]] == ["0.1", "0.0", "0.0"]
    assert '"seconds":0.05' in received["ann"][1]


def test_stream_ends_with_the_session(start_app: StartApp, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("bibliograph.events.KEEP_ALIVE", 0.01)
    app = start_app()
    app.add_user("ann")
    user = app.core.access.find_user("ann")
    answers: list[User | None] = [user, None]

    async def read() -> list[str]:
        return [message async for message in app.core.events.stream(user, lambda: answers.pop(0))]

    assert app.client.portal is not None
    assert app.client.portal.call(read) == ['data: {"type":"core.connected","data":{}}\n\n', ": keep-alive\n\n"]


def receive(app: RunningApp, usernames: list[str], events: list[ClientEvent]) -> dict[str, list[str]]:
    """Open a stream per user, emit events and return what each stream receives."""

    async def run() -> dict[str, list[str]]:
        users = [app.core.access.find_user(username) for username in usernames]
        streams = [app.core.events.stream(user, lambda: None) for user in users]
        for stream in streams:
            assert (await anext(stream)).startswith("data: ")
        for event in events:
            app.core.events.emit(event)
        await app.core.events.settled()
        received: dict[str, list[str]] = {username: [] for username in usernames}
        for username, stream in zip(usernames, streams, strict=True):
            try:
                while True:
                    received[username].append(await asyncio.wait_for(anext(stream), 0.2))
            except TimeoutError:
                pass
        return received

    assert app.client.portal is not None
    return app.client.portal.call(run)
