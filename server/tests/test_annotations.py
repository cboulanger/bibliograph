from typing import Any

import pytest
from bibliograph.plugin_api import Event, File, JobContext, Permission, get, job, migration, on, on_start
from bibliograph.runtime.annotations import Listener, Route, Starter, annotations


class Happened(Event):
    """Something."""


class Other(Event):
    """Something else."""


def test_subclasses_inherit_annotations() -> None:
    class Base:
        @get("/a")
        def first(self) -> int:
            return 1

        @on_start
        @on(Happened)
        def second(self, event: Happened) -> None: ...

        @get("/c")
        def third(self) -> int:
            return 3

    class Child(Base):
        def first(self) -> int:
            return 10

        @get("/d")
        def third(self) -> int:
            return 30

    found = [(name, annotation) for name, annotation in annotations(Child)]
    assert [name for name, _ in found] == ["first", "second", "second", "third"]
    assert [type(annotation) for _, annotation in found] == [Route, Listener, Starter, Route]
    assert isinstance(found[3][1], Route) and found[3][1].path == "/d"


def wrong_event_type(self: object, event: Other) -> None: ...
def no_event_type(self, event): ...  # type: ignore[no-untyped-def]
def not_async(self: object, job: JobContext) -> None: ...
async def no_context(self: object, params: int) -> None: ...


@pytest.mark.parametrize(
    ("decorate", "function"),
    [
        (lambda function: on(Happened)(function), wrong_event_type),
        (lambda function: on(Happened)(function), no_event_type),
        (lambda function: on("happened")(function), wrong_event_type),  # type: ignore[arg-type]
        (lambda function: job("x")(function), not_async),
        (lambda function: job("x")(function), no_context),
        (lambda function: get("no-slash")(function), not_async),
        (lambda function: get("/notes", Permission.EDIT)(function), not_async),
        (lambda function: get("/{library}/notes")(function), not_async),
        (lambda function: get("/api/notes", at_root=True)(function), not_async),
        (lambda function: get("/{path:path}", at_root=True)(function), not_async),
        (lambda function: get("/notes", at_root=True)(function), not_async),
        (lambda function: migration(File.APP, 0)(function), not_async),
        (lambda function: on_start(function), 1),
    ],
)
def test_mistakes_are_found_when_the_class_is_defined(decorate: Any, function: Any) -> None:
    with pytest.raises(TypeError):
        decorate(function)
