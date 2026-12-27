import json
import time
from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.library_settings import LibrarySettings
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient
from inference_kit.testing import FakeService

from conftest import StartApp

URL = "/api/v1/plugins/graph_questions/libraries/books/questions"
INFERENCE = "/api/v1/plugins/inference"
ITEMS = "/api/v1/plugins/references/libraries/books/items"
CITES = "http://purl.org/spar/cito/cites"
QUERY = "# Alle Titel\nSELECT ?item { ?item dcterms:title ?title }"

Json = dict[str, Any]


@pytest.fixture
def service() -> Iterator[FakeService]:
    with FakeService(answer=QUERY) as service:
        yield service


@pytest.fixture
def app(start_app: StartApp, service: FakeService) -> RunningApp:
    app = start_app()
    app.add_user("ann", "books", Right.EDIT)
    app.add_user("bob", "books", Right.VIEW)
    app.add_user("eve", "other", Right.VIEW)
    admin = app.login("admin")
    values = {"name": "Local", "address": service.address}
    assert admin.post(f"{INFERENCE}/services/endpoints", json={"values": values}).status_code == 204
    assert admin.put(f"{INFERENCE}/default", json={"model": "endpoint-local/fake-model"}).status_code == 204
    settings = "/api/v1/plugins/access_admin/plugin-settings/graph"
    assert admin.put(settings, json={"base": "https://library.example.org"}).status_code < 300
    allow(app, True)
    return app


def allow(app: RunningApp, allowed: bool) -> None:
    [settings] = [each for plugin, each in app.core.services.all(LibrarySettings) if plugin == "inference"]
    settings.change("books", {"allowed": allowed})


def result(client: TestClient, **question: str) -> Json:
    started = client.post(URL, json=question)
    assert started.status_code == 200, started.text
    for _ in range(200):
        job: Json = client.get(f"/api/v1/jobs/{started.json()['job']}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.05)
    raise AssertionError("The job does not end")


def test_question(app: RunningApp, service: FakeService) -> None:
    ann = app.login("ann")
    ann.post(ITEMS, json=[{"key": "A", "type": "book", "fields": {"title": "Confidential"}}])
    job = result(app.login("bob"), text="Welche Titel gibt es?")
    assert job["result"] == {"query": QUERY, "remark": "Alle Titel"}
    sent = json.dumps(service.requests[-1].body, ensure_ascii=False)
    assert "Welche Titel gibt es?" in sent and CITES in sent and "first attempt" not in sent
    assert "Confidential" not in sent
    result(ann, text="Which?", query="SELECT {", problem="Line 1")
    sent = json.dumps(service.requests[-1].body)
    assert "SELECT {" in sent and "Line 1" in sent


def test_who_may_ask(app: RunningApp) -> None:
    assert app.login("eve").post(URL, json={"text": "What?"}).status_code == 404
    bob = app.login("bob")
    assert bob.post(URL, json={"text": " "}).status_code == 400
    allow(app, False)
    assert bob.post(URL, json={"text": "What?"}).status_code == 403


def count(service: FakeService) -> int:
    return sum(request.method == "POST" for request in service.requests)


def test_no_query(app: RunningApp, service: FakeService) -> None:
    service.answer = "# NOT POSSIBLE: Das Wetter steht nicht im Graphen"
    job = result(app.login("bob"), text="Wie wird das Wetter?")
    assert job["status"] == "error"
    message = json.dumps(job, ensure_ascii=False)
    assert "Das Wetter steht nicht im Graphen" in message and "NOT POSSIBLE" not in message
    assert count(service) == 1
    service.answer = "# Forgotten"
    assert result(app.login("bob"), text="Which?")["status"] == "error"
    assert count(service) == 3, "It is asked again if it has not refused"
    assert "The query is missing" in json.dumps(service.requests[-1].body)


@pytest.fixture
def reading() -> Any:
    """The module of the plugin, which has its name only while the plugin runs."""
    import sys

    [module] = [module for name, module in sys.modules.items() if name.endswith("graph_questions.translating")]
    return module


def test_answers_with_markdown(app: RunningApp, reading: Any) -> None:
    for answer in (
        QUERY,
        f"```sparql\n{QUERY}\n```",
        f"Here it is:\n\n```\n{QUERY}\n```\nI hope this helps.",
        f"```SPARQL\n{QUERY}",
    ):
        assert reading.read_query(answer) == (QUERY, "Alle Titel"), answer
    assert reading.read_query("ASK{ ?a ?b ?c }") == ("ASK{ ?a ?b ?c }", "")
    started = time.monotonic()
    with pytest.raises(Exception, match="could not be translated"):
        reading.read_query("#" * 1_000_000)
    assert time.monotonic() - started < 2


def test_what_the_model_is_told(app: RunningApp, reading: Any) -> None:
    text = reading.instructions([], date(2026, 12, 27))
    assert "2026-12-27" in text
    for name in ("{examples}", "{terms}", "{today}"):
        assert name not in text


def test_the_examples_work(app: RunningApp, reading: Any) -> None:
    """They describe the graph correctly: each one finds the items that were made for it."""
    ann = app.login("ann")

    def author(family: str, given: str) -> Json:
        return {"role": "author", "family": family, "given": given}

    cites = {"predicate": CITES, "kind": "item", "object": "W"}
    article = {"title": "Law in modern society", "publicationTitle": "Law Review", "date": "1993-05"}
    items = [
        {"key": "L", "type": "journalArticle", "fields": article, "creators": [author("Luhmann", "Niklas")]},
        {"key": "W", "type": "book", "fields": {"title": "Economy"}, "creators": [author("Weber", "Max")]},
        {
            "key": "C",
            "type": "book",
            "fields": {"title": "C"},
            "creators": [author("Smith", "Al")],
            "statements": [cites],
        },
    ]
    assert [each["status"] for each in ann.post(ITEMS, json=items).json()] == ["saved"] * 3
    expected = [
        ["Law in modern society"],
        ["Al Smith"],
        ["Law Review"],
        ["C", "Law in modern society"],
        [],
        [],
        ["C"],
        [],
    ]
    for query, labels in zip(reading.EXAMPLES.values(), expected, strict=True):
        found = ann.post("/api/v1/plugins/graph/queries", json={"libraries": ["books"], "text": query}).json()
        assert [row[0]["label"] for row in found["rows"]] == labels, query
