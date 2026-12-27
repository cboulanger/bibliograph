import io
import json
import time
from collections.abc import Iterator
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.library_settings import LibrarySettings
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient
from inference_kit.testing import FakeService
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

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


def make_pdf(*pages: str) -> bytes:
    """A PDF with a line of text on each page. A page without text is empty."""
    writer = PdfWriter()
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    for text in pages:
        page = writer.add_blank_page(600, 800)
        fonts = DictionaryObject({NameObject("/F1"): font})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts})
        content = DecodedStreamObject()
        content.set_data(f"BT /F1 10 Tf 20 700 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = content
    target = io.BytesIO()
    writer.write(target)
    return target.getvalue()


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
    pdf = make_pdf("Contents " * 20, "Bibliography: Ehrlich " * 10)
    job = result(ann, post_pdf(ann, pdf, pages="2"))
    assert len(job["result"]["items"]) == 1
    sent = str(service.requests[-1].body)
    assert "Bibliography" in sent
    assert "Contents" not in sent

    for content, pages, message in (
        (pdf, "3", "only 2 pages"),
        (b"no PDF", "", "cannot be read as a PDF"),
        (make_pdf("", ""), "", "images instead of text"),
    ):
        assert message in json.dumps(result(ann, post_pdf(ann, content, pages=pages)))
    for pages in ("a", "3-2", "0", "1-", "²"):
        assert post_pdf(ann, pdf, pages=pages).status_code == 400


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
