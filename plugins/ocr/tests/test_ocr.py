import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp, simple_pdf
from fastapi.testclient import TestClient
from ocr_kit.base import OcrEngine, OcrOptionValue, OcrResult, OcrUserError
from ocr_kit.messages import user_message
from ocr_kit.ocrmypdf import OcrmypdfEngine
from ocr_kit.progress import report_progress
from ocr_kit.text_quality import analyze_text_layer
from pypdf import PdfReader

from conftest import StartApp

PLUGIN = "/api/v1/plugins/ocr/libraries"
ITEMS = "/api/v1/plugins/references/libraries"
KINDS = pytest.mark.parametrize("library", ["local", "remote"])
TEXT = "The society of the present is a society of organizations, and its law follows from this. Nobody has planned it, but everybody lives in it."
RECOGNIZED = simple_pdf(TEXT)

Json = dict[str, Any]


class FakeEngine(OcrEngine):
    """Finds the same text in all PDFs."""

    def __init__(self) -> None:
        self.runs: list[tuple[list[str], bool]] = []
        self.started = threading.Event()
        self.goes_on = threading.Event()
        self.goes_on.set()

    def is_available(self) -> bool:
        return True

    def get_languages(self) -> list[str]:
        return ["de", "en", "la"]

    def recognize(
        self,
        input_path: Path,
        output_path: Path,
        languages: list[str],
        options: dict[str, OcrOptionValue],
        rebuild: bool = False,
    ) -> OcrResult:
        self.runs.append((languages, rebuild))
        report_progress(user_message("plugin.ocrmypdf:phases.recognizing"), 1, 2, "page")
        self.started.set()
        while not self.goes_on.wait(0.01):
            report_progress(user_message("plugin.ocrmypdf:phases.recognizing"), 1, 2, "page")
        if b"PASSWORD" in input_path.read_bytes():
            raise OcrUserError("plugin.ocrmypdf:errors.password_protected")
        output_path.write_bytes(RECOGNIZED)
        return OcrResult()


@pytest.fixture
def engine(monkeypatch: pytest.MonkeyPatch) -> FakeEngine:
    engine = FakeEngine()
    # The plugin gets it instead of its own when it starts
    monkeypatch.setattr(OcrmypdfEngine, "__new__", lambda cls: engine)
    return engine


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", "ocr", plugin_dirs=directories)
    for library in ("local", "remote"):
        app.core.libraries.add(library, library.title(), library)
        app.core.access.set_library(app.core.access.add_project(library).id, library)
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    client = app.add_user("ann", "local", Right.EDIT)
    access = app.core.access
    access.set_member(access.find_project("remote").id, access.find_user("ann").id, Right.EDIT)
    return client


def attach(client: TestClient, library: str, content: bytes, language: str = "", name: str = "scan.pdf") -> str:
    """Create the item A with a file, and return the key of the attachment."""
    fields = {"title": "Law", **({"language": language} if language else {})}
    saved = client.post(f"{ITEMS}/{library}/items", json=[{"key": "A", "type": "book", "fields": fields}])
    assert saved.json()[0]["status"] == "saved", saved.text
    headers = {"Content-Type": "application/pdf"}
    url = f"{ITEMS}/{library}/items/A/files"
    response = client.post(url, params={"name": name}, content=content, headers=headers)
    assert response.status_code == 200, response.text
    return str(response.json()["key"])


def start(client: TestClient, library: str, key: str, **options: Any) -> Any:
    body = {"languages": ["de"], **options}
    return client.post(f"{PLUGIN}/{library}/attachments/{key}/recognitions", json=body)


def finish(client: TestClient, response: Any) -> Json:
    assert response.status_code == 200, response.text
    for _ in range(3000):
        job: Json = client.get(f"/api/v1/jobs/{response.json()['job']}").json()
        if job["status"] in ("done", "error", "cancelled"):
            return job
        time.sleep(0.02)
    raise AssertionError("The job does not end")


def files(client: TestClient, library: str) -> dict[str, bytes]:
    """The files of the item A by their names."""
    children = client.get(f"{ITEMS}/{library}/items/A/children").json()
    return {
        each["fields"]["filename"]: client.get(f"{ITEMS}/{library}/items/{each['key']}/file").content
        for each in children
    }


def scan(path: Path) -> bytes:
    """A PDF with an image of a text."""
    subprocess.run([sys.executable, Path(__file__).parent / "e2e" / "scan.py", path, TEXT], check=True)
    return path.read_bytes()


@KINDS
def test_replace_the_file(engine: FakeEngine, ann: TestClient, library: str) -> None:
    key = attach(ann, library, simple_pdf(""))
    choice = ann.get(f"{PLUGIN}/{library}/attachments/{key}/languages").json()
    assert choice["languages"] == ["de", "en", "la"]
    job = finish(ann, start(ann, library, key, languages=["la", "de"]))
    assert job["result"] == {"outcome": "replaced", "attachment": key}, job
    assert engine.runs == [(["la", "de"], False)]
    assert files(ann, library) == {"scan.pdf": RECOGNIZED}


@KINDS
def test_keep_the_old_file(engine: FakeEngine, ann: TestClient, library: str) -> None:
    old = simple_pdf("")
    key = attach(ann, library, old)
    assert finish(ann, start(ann, library, key, keep_old=True))["status"] == "done"
    assert files(ann, library) == {"scan.pdf": RECOGNIZED, "scan (original).pdf": old}


@KINDS
def test_the_file_has_changed_in_the_meantime(engine: FakeEngine, ann: TestClient, library: str) -> None:
    key = attach(ann, library, simple_pdf(""))
    engine.goes_on.clear()
    started = start(ann, library, key)
    assert engine.started.wait(10)
    url = f"{ITEMS}/{library}/items/{key}/file"
    other = simple_pdf("Another file")
    seen = ann.get(url).headers["ETag"].strip('"')
    assert ann.put(url, params={"seen": seen}, content=other).status_code == 200
    engine.goes_on.set()
    result = finish(ann, started)["result"]
    assert result["outcome"] == "added"
    assert result["attachment"] != key
    assert files(ann, library) == {"scan.pdf": other, "scan (text).pdf": RECOGNIZED}


def test_a_pdf_with_text(engine: FakeEngine, ann: TestClient) -> None:
    old = simple_pdf(TEXT, TEXT)
    key = attach(ann, "local", old)
    assert finish(ann, start(ann, "local", key))["result"] == {"outcome": "unchanged", "attachment": key}
    assert files(ann, "local") == {"scan.pdf": old}
    assert finish(ann, start(ann, "local", key, rebuild=True))["result"]["outcome"] == "replaced"
    assert engine.runs == [(["de"], True)]


def test_scans_with_a_note(engine: FakeEngine, ann: TestClient) -> None:
    note = "This content was downloaded from a library."
    key = attach(ann, "local", simple_pdf(note, note))
    assert finish(ann, start(ann, "local", key))["result"]["outcome"] == "replaced"
    assert engine.runs == [(["de"], True)], "Otherwise the engine leaves out pages with a text"


def test_cancel(engine: FakeEngine, ann: TestClient) -> None:
    old = simple_pdf("")
    key = attach(ann, "local", old)
    engine.goes_on.clear()
    started = start(ann, "local", key)
    assert engine.started.wait(10)
    job = started.json()["job"]
    assert ann.post(f"/api/v1/jobs/{job}/cancel").status_code < 300
    assert finish(ann, started)["status"] == "cancelled"
    assert files(ann, "local") == {"scan.pdf": old}
    # The next one starts only after the engine has stopped
    engine.goes_on.set()
    assert finish(ann, start(ann, "local", key))["status"] == "done"


def test_the_language_of_the_item(engine: FakeEngine, ann: TestClient) -> None:
    key = attach(ann, "local", simple_pdf(""), "de-CH")

    def selected(language: str) -> list[str]:
        item = ann.get(f"{ITEMS}/local/items/A").json()
        change = {"key": "A", "version": item["version"], "fields": {"language": language}}
        assert ann.post(f"{ITEMS}/local/items", json=[change]).json()[0]["status"] == "saved"
        choice: Json = ann.get(f"{PLUGIN}/local/attachments/{key}/languages").json()
        languages: list[str] = choice["selected"]
        return languages

    assert ann.get(f"{PLUGIN}/local/attachments/{key}/languages").json()["selected"] == ["de"]
    assert selected("lat") == ["la"]
    assert selected("fr") == ["en"], "It is not installed"
    assert selected("German, perhaps") == ["en"]
    assert selected("") == ["en"]


def test_refused(engine: FakeEngine, app: RunningApp, ann: TestClient) -> None:
    key = attach(ann, "local", simple_pdf("PASSWORD"))
    assert "password" in finish(ann, start(ann, "local", key, rebuild=True))["error"]["message"]
    assert start(ann, "local", key, languages=["fr"]).status_code == 400
    assert start(ann, "local", key, languages=[]).status_code == 422
    assert start(ann, "local", "A").status_code == 404, "This is the item"
    bob = app.add_user("bob", "local", Right.VIEW)
    assert start(bob, "local", key).status_code == 403


def test_without_tesseract(start_app: StartApp, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(OcrmypdfEngine, "is_available", lambda self: False)
    plugins = start_app("ocr").login("admin").get("/api/v1/plugins").json()
    [plugin] = [each for each in plugins if each["id"] == "ocr"]
    assert plugin["status"] == "failed"
    assert "'tesseract'" in plugin["error"]


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Needs the program tesseract. The workflow installs it")
def test_real_recognition(ann: TestClient, tmp_path: Path) -> None:
    key = attach(ann, "local", scan(tmp_path / "scan.pdf"), "en")
    assert finish(ann, start(ann, "local", key, languages=["en"]))["result"]["outcome"] == "replaced"
    result = tmp_path / "result.pdf"
    result.write_bytes(files(ann, "local")["scan.pdf"])
    text = " ".join(PdfReader(result).pages[0].extract_text().split())
    assert "society of organizations" in text
    assert analyze_text_layer(result).status == "good"
