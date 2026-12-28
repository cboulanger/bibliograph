import threading
from collections.abc import Callable
from pathlib import Path

import httpx2
import pytest
from bibliograph import web
from bibliograph.errors import NotFound, ServiceUnavailable
from bibliograph.web import Answer, RawAnswer, Upload, WebClient, WebService

ADDRESS = "https://service.example"


def service(*answers: httpx2.Response | Exception, asked: list[httpx2.Request] | None = None) -> WebService:
    waiting = iter(answers)

    def answer(request: httpx2.Request) -> httpx2.Response:
        if asked is not None:
            asked.append(request)
        result = next(waiting)
        if isinstance(result, Exception):
            raise result
        return result

    client = WebClient()
    client.answer_with(answer)
    return WebService(client, "Example", ADDRESS)


def test_requests() -> None:
    asked: list[httpx2.Request] = []
    example = service(httpx2.Response(200, json={"found": 1}), httpx2.Response(200, json={"token": "t"}), asked=asked)
    assert example.get_json("/works", {"q": "ä & b", "rows": 2}) == {"found": 1}
    assert example.post_form("/token", {"id": "x"}) == {"token": "t"}
    assert dict(asked[0].url.params) == {"q": "ä & b", "rows": "2"}
    assert asked[0].headers["User-Agent"].startswith("Bibliograph/")
    assert asked[1].read() == b"id=x"


def test_busy_services_are_asked_again(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    monkeypatch.setattr("bibliograph.web.time.sleep", waits.append)
    busy = httpx2.Response(429, headers={"Retry-After": "2"})
    assert service(busy, httpx2.Response(503), httpx2.Response(200, json=[])).get_json() == []
    assert waits == [2.0, 1.0]
    with pytest.raises(ServiceUnavailable, match="too many requests"):
        service(httpx2.Response(429, headers={"Retry-After": "3600"})).get_json()


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (httpx2.Response(500), "error 500"),
        (httpx2.Response(403), "key may be missing"),
        (httpx2.Response(200, text="<html>"), "cannot be read"),
        (httpx2.Response(200, content=b"x" * (web.MAX_SIZE + 1)), "too long"),
        (httpx2.ConnectTimeout("key=secret"), "does not answer"),
        (httpx2.ConnectError("key=secret"), "cannot be reached"),
    ],
)
def test_errors_have_messages_for_users(answer: httpx2.Response | Exception, message: str) -> None:
    with pytest.raises(ServiceUnavailable, match=message) as raised:
        service(answer).get_json("", {"key": "secret"})
    assert "secret" not in raised.value.message


class Found(Answer):
    total: int = 0
    names: list[str] = []


def test_answers_with_a_structure() -> None:
    found = service(httpx2.Response(200, json={"total": None, "names": ["a", 1], "more": 1})).get(Found)
    assert (found.total, found.names) == (0, ["a", "1"])
    with pytest.raises(ServiceUnavailable, match="cannot be read"):
        service(httpx2.Response(200, json=["a"])).get(Found)


def test_what_does_not_exist() -> None:
    with pytest.raises(NotFound):
        service(httpx2.Response(404)).get_json("/works/1")


def send(example: WebService, path: Path, waiting: Callable[[], None] = lambda: None) -> RawAnswer:
    path.write_bytes(b"content of the file")
    upload = Upload("input", path, "application/pdf")
    return example.send_file("/read", {"more": "1"}, upload, timeout=5, waiting=waiting)


def test_send_a_file(tmp_path: Path) -> None:
    received: list[bytes] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        received.append(request.read())
        return httpx2.Response(500, text="Reason")

    client = WebClient()
    client.answer_with(answer)
    assert send(WebService(client, "Example", ADDRESS), tmp_path / "a.pdf") == RawAnswer(500, b"Reason")
    for part in (b"content of the file", b'filename="a.pdf"', b"application/pdf", b'name="more"'):
        assert part in received[0]
    with pytest.raises(ServiceUnavailable, match="not answered in time"):
        send(service(httpx2.ReadTimeout("")), tmp_path / "a.pdf")
    with pytest.raises(ServiceUnavailable, match="cannot be reached"):
        send(service(httpx2.ConnectError("")), tmp_path / "a.pdf")


def test_stop_waiting_for_an_answer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(web, "INTERVAL", 0.01)
    end = threading.Event()

    def answer(_: httpx2.Request) -> httpx2.Response:
        end.wait(5)
        return httpx2.Response(200)

    def stop() -> None:
        raise InterruptedError

    client = WebClient()
    client.answer_with(answer)
    with pytest.raises(InterruptedError):
        send(WebService(client, "Example", ADDRESS), tmp_path / "a.pdf", stop)
    end.set()
