import json
import time
from collections.abc import Iterator
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.extraction_api import ExtractorsChanged
from bibliograph.library_settings import LibrarySettings
from bibliograph.testing import RunningApp, simple_pdf
from fastapi.testclient import TestClient
from inference_kit.testing import FakeService

from conftest import StartApp

URL = "/api/v1/plugins/text_import/libraries/books"
INFERENCE = "/api/v1/plugins/inference"
TEXT = "Ehrlich, Eugen, Grundlegung der Soziologie des Rechts, München/Leipzig 1913."
ANSWER = [
    {
        "type": "book",
        "title": "Grundlegung der Soziologie des Rechts",
        "date": "1913",
        "place": "München/Leipzig",
        "creators": [{"role": "author", "family": "Ehrlich", "given": "Eugen"}],
        "DOI": "10.1000/invented",
    }
]

Json = dict[str, Any]


@pytest.fixture
def service() -> Iterator[FakeService]:
    with FakeService(answer=json.dumps(ANSWER)) as service:
        yield service


@pytest.fixture
def app(start_app: StartApp, service: FakeService) -> RunningApp:
    app = start_app()
    app.add_user("ann", "books", Right.EDIT)
    app.add_user("bob", "books", Right.VIEW)
    admin = app.login("admin")
    values = {"name": "Local", "address": service.address}
    assert admin.post(f"{INFERENCE}/services/endpoints", json={"values": values}).status_code == 204
    model = {"model": "endpoint-local/fake-model"}
    assert admin.put(f"{INFERENCE}/default", json=model).status_code == 204
    [settings] = [each for plugin, each in app.core.services.all(LibrarySettings) if plugin == "inference"]
    settings.change("books", {"allowed": True})
    return app


def result(client: TestClient, started: Any) -> Json:
    assert started.status_code == 200, started.text
    for _ in range(200):
        job: Json = client.get(f"/api/v1/jobs/{started.json()['job']}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.05)
    raise AssertionError("The job does not end")


def post_pdf(client: TestClient, content: bytes, **query: str) -> Any:
    return client.post(f"{URL}/pdfs", content=content, params=query, headers={"Content-Type": "application/pdf"})


def test_text(app: RunningApp, service: FakeService) -> None:
    ann = app.login("ann")
    job = result(ann, ann.post(f"{URL}/texts", json={"text": TEXT}))
    [item] = job["result"]["items"]
    assert item["fields"] == {
        "title": "Grundlegung der Soziologie des Rechts",
        "date": "1913",
        "place": "München/Leipzig",
    }
    assert TEXT in str(service.requests[-1].body)
    assert ann.get("/api/v1/plugins/references/libraries/books/items").json()["total"] == 0
    imported = ann.post("/api/v1/plugins/sources/libraries/books/items", json={"items": [item]}).json()
    assert len(imported["keys"]) == 1
    [row] = ann.get(f"{INFERENCE}/usage").json()
    assert row["calls"] == 1


def test_pdf(app: RunningApp, service: FakeService) -> None:
    ann = app.login("ann")
    pdf = simple_pdf("Contents " * 20, "Bibliography: Ehrlich " * 10)
    job = result(ann, post_pdf(ann, pdf, pages="2"))
    assert len(job["result"]["items"]) == 1
    sent = str(service.requests[-1].body)
    assert "Bibliography" in sent
    assert "Contents" not in sent

    for content, pages, message in (
        (pdf, "3", "only 2 pages"),
        (b"no PDF", "", "cannot be read as a PDF"),
        (simple_pdf("", ""), "", "images instead of text"),
    ):
        assert message in json.dumps(result(ann, post_pdf(ann, content, pages=pages)))
    for pages in ("a", "3-2", "0", "1-", "²"):
        assert post_pdf(ann, pdf, pages=pages).status_code == 400


def extract(client: TestClient, pdf: bytes) -> Any:
    items = "/api/v1/plugins/references/libraries/books/items"
    client.post(items, json=[{"key": "A", "type": "book", "fields": {"title": "Law"}}])
    return client.post(
        "/api/v1/plugins/reference_extraction/libraries/books/items/A/pdfs",
        params={"service": "text_import", "name": "a.pdf"},
        content=pdf,
        headers={"Content-Type": "application/pdf"},
    )


def test_extraction_service(app: RunningApp, service: FakeService) -> None:
    ann = app.login("ann")
    job = result(ann, extract(ann, simple_pdf("Introduction to the sociology of law. " * 5, f"{TEXT} " * 2)))
    assert job["result"]["found"] == 1, job
    page = ann.get("/api/v1/plugins/citation_links/libraries/books/items/A/citing").json()
    [reference] = [each["reference"] for each in page["items"]]
    assert reference["places"] == ["p. 2"]
    assert reference["text"].startswith("Ehrlich, Eugen, Grundlegung")
    assert reference["service"] == "Language model"

    error = json.dumps(result(ann, extract(ann, simple_pdf("Sociology " * 25_000))))
    assert "too long" in error
    service.answer = "[]"
    assert "No references" in json.dumps(result(ann, extract(ann, simple_pdf("Sociology " * 30))))


def test_the_service_is_offered_only_where_it_is_allowed(app: RunningApp) -> None:
    ann = app.login("ann")
    url = "/api/v1/plugins/reference_extraction/libraries/books/services"
    assert [each["id"] for each in ann.get(url).json()] == ["text_import"]
    [settings] = [each for plugin, each in app.core.services.all(LibrarySettings) if plugin == "inference"]
    settings.change("books", {"allowed": False})
    assert ann.get(url).json() == []
    assert extract(ann, simple_pdf(TEXT)).status_code == 400


def test_others_learn_that_the_service_is_offered_elsewhere(app: RunningApp) -> None:
    app.settle()  # The fixture has allowed it
    changes: list[ExtractorsChanged] = []
    app.core.events.subscribe(ExtractorsChanged, "test", changes.append)
    [settings] = [each for plugin, each in app.core.services.all(LibrarySettings) if plugin == "inference"]
    settings.change("books", {"allowed": False})
    app.settle()
    assert len(changes) == 1


def test_who_may_use_it(app: RunningApp) -> None:
    assert app.login("bob").post(f"{URL}/texts", json={"text": TEXT}).status_code == 403
    ann = app.login("ann")
    assert ann.post(f"{URL}/texts", json={"text": " "}).status_code == 400
    [settings] = [each for plugin, each in app.core.services.all(LibrarySettings) if plugin == "inference"]
    settings.change("books", {"allowed": False})
    response = ann.post(f"{URL}/texts", json={"text": TEXT})
    assert response.status_code == 403
    assert "administrator" in response.json()["message"]


def test_provider_refuses(app: RunningApp, service: FakeService) -> None:
    ann = app.login("ann")
    service.refusals.append((400, {}, {"error": {"message": "No"}}))
    job = result(ann, ann.post(f"{URL}/texts", json={"text": TEXT}))
    assert job["status"] == "error"
    assert "Local" in json.dumps(job)
