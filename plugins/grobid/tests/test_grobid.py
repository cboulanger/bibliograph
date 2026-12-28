"""No test asks a real server. The answers follow the code of GROBID, see tei-references."""

import sys
import time
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from bibliograph.access import Right
from bibliograph.testing import RunningApp, simple_pdf
from fastapi.testclient import TestClient

from conftest import StartApp

ADDRESS = "http://grobid.test:8070"
ITEMS = "/api/v1/plugins/references/libraries/books/items"
PLUGIN = "/api/v1/plugins/reference_extraction/libraries/books"
SETTINGS = "/api/v1/plugins/access_admin/plugin-settings"
TEXT = (
    "This article has a text layer, and the text is long enough, so that nobody takes the document for a scanned one."
)

PAGE = """<html><select id="other"><option value="x">Other</option></select>
<select id="flavor" name="flavor"><option value="" selected>No flavor</option>
<option value="sdo/ietf" >SDO IETF</option><option value="article/light" >Light</option>
<option value="article/footnotes-refs">Article,
 footnotes refs</option></select></html>"""

ENTRY = """<biblStruct xml:id="b0" n="3"><monogr><title level="m">Grundlegung der Soziologie</title><author><persName>
<forename type="first">Eugen</forename><surname>Ehrlich</surname></persName></author><imprint>
<date type="published" when="1913">1913</date></imprint></monogr>
<note type="raw_reference">Ehrlich, Grundlegung der Soziologie, 1913</note></biblStruct>"""
IBID = """<biblStruct><monogr><imprint/></monogr><note type="raw_reference">Ebd.</note></biblStruct>"""

Json = dict[str, Any]


def tei(flavor: str = "null") -> str:
    return f"""<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><encodingDesc><appInfo><application><label
        type="parameters">startPage=-1, endPage=-1, flavor={flavor}</label></application></appInfo></encodingDesc>
        </teiHeader><text><back><listBibl>{ENTRY}{IBID}</listBibl></back></text></TEI>"""


class Server:
    """Answers like GROBID."""

    def __init__(self) -> None:
        self.page = PAGE
        self.answers: list[Callable[[], httpx2.Response]] = []
        """To the next PDFs. The last one is used again and again"""
        self.requests: list[tuple[str, str, httpx2.Headers]] = []
        """Path, content and headers of the requests with PDFs"""

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        assert str(request.url).startswith(ADDRESS)
        match request.url.path:
            case "/api/version":
                return httpx2.Response(200, json={"version": "0.8.2", "revision": "x"})
            case "/":
                return httpx2.Response(200, text=self.page)
            case path:
                self.requests.append((path, request.read().decode(errors="replace"), request.headers))
                return (self.answers.pop(0) if len(self.answers) > 1 else self.answers[0])()


@pytest.fixture
def server() -> Server:
    return Server()


@pytest.fixture
def app(start_app: StartApp, server: Server) -> RunningApp:
    app = start_app()
    app.core.web.answer_with(server)
    app.add_user("ann", "books", Right.EDIT)
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    client = app.login("ann")
    item = {"key": "A", "type": "book", "fields": {"title": "Reflexive law"}}
    assert client.post(ITEMS, json=[item]).json()[0]["status"] == "saved"
    return client


@pytest.fixture
def admin(app: RunningApp) -> TestClient:
    client = app.login("admin")
    assert client.put(f"{SETTINGS}/grobid", json={"address": ADDRESS + "/"}).status_code == 204
    wait_for(lambda: len(flavors(client)) > 1)
    return client


def wait_for(test: Callable[[], bool]) -> None:
    for _ in range(300):
        if test():
            return
        time.sleep(0.02)
    raise AssertionError("This does not happen")


def flavors(admin: TestClient) -> Json:
    """The flavors in the settings, and whether they have a tick at first."""
    [settings] = [each for each in admin.get(SETTINGS).json() if each["plugin"] == "grobid"]
    [field] = [each for each in settings["fields"] if each["id"] == "flavors"]
    return {entry["values"]["flavor"]: entry["enabled"] for entry in field["entries"]["known"]}


def services(client: TestClient) -> dict[str, str]:
    return {each["id"]: each["label"] for each in client.get(f"{PLUGIN}/services").json()}


def read(client: TestClient, service: str) -> Json:
    response = client.post(
        f"{PLUGIN}/items/A/pdfs",
        params={"service": service, "name": "article.pdf"},
        content=simple_pdf(TEXT),
        headers={"Content-Type": "application/pdf"},
    )
    assert response.status_code == 200, response.text
    job: Json = {}

    def is_finished() -> bool:
        job.update(client.get(f"/api/v1/jobs/{response.json()['job']}").json())
        return job["status"] in ("done", "error")

    wait_for(is_finished)
    return job


def test_flavors(ann: TestClient, admin: TestClient) -> None:
    assert flavors(admin) == {"": True, "sdo/ietf": False, "article/footnotes-refs": True}
    assert services(ann) == {
        "grobid-standard": "GROBID: Standard",
        "grobid-article-footnotes-refs": "GROBID: Article, footnotes refs",
    }
    own = {"id": "mine", "values": {"flavor": "my/flavor", "name": "Mine"}, "enabled": True}
    value = {"own": [own], "enabled": {"standard": False, "sdo-ietf": True}}
    assert admin.put(f"{SETTINGS}/grobid", json={"flavors": value}).status_code == 204
    assert set(services(ann)) == {"grobid-sdo-ietf", "grobid-article-footnotes-refs", "grobid-mine"}


def test_own_entry_that_the_server_names_later(ann: TestClient, admin: TestClient, server: Server) -> None:
    own = {"id": "sdo-3gpp", "values": {"flavor": "sdo/3gpp", "name": "Mine"}, "enabled": True}
    assert admin.put(f"{SETTINGS}/grobid", json={"flavors": {"own": [own], "enabled": {}}}).status_code == 204
    server.page = PAGE.replace("sdo/ietf", "sdo/3gpp")
    assert "sdo/3gpp" in admin.post(f"{SETTINGS}/grobid/check").json()["message"]
    assert services(ann)["grobid-sdo-3gpp"] == "GROBID: Mine"


def test_without_address(app: RunningApp, ann: TestClient) -> None:
    assert services(ann) == {}
    admin = app.login("admin")
    assert admin.put(f"{SETTINGS}/grobid", json={"address": "localhost:8070"}).status_code == 400


def test_check(admin: TestClient, server: Server) -> None:
    message = admin.post(f"{SETTINGS}/grobid/check").json()["message"]
    assert "0.8.2" in message
    assert "article/footnotes-refs" in message
    assert "article/light" not in message
    server.page = "<html></html>"
    assert "names no flavors" in admin.post(f"{SETTINGS}/grobid/check").json()["message"]
    assert flavors(admin) == {"": True}


def test_read_with_a_flavor(ann: TestClient, admin: TestClient, server: Server) -> None:
    server.answers = [lambda: httpx2.Response(200, text=tei("article/footnotes-refs"))]
    job = read(ann, "grobid-article-footnotes-refs")
    assert job["result"]["new"] == 1, job
    assert job["result"]["problems"] == ["Left out, because they name no publication: 1"]
    [(path, content, _)] = server.requests
    assert path == "/api/processFulltextDocument"
    assert "article/footnotes-refs" in content
    assert "%PDF" in content
    [row] = ann.get("/api/v1/plugins/citation_links/libraries/books/items/A/citing").json()["items"]
    reference = row["reference"]
    assert (reference["creators"], reference["year"], reference["places"]) == ("Ehrlich", "1913", ["3"])
    assert reference["text"] == "Ehrlich, Grundlegung der Soziologie, 1913"


def test_read_without_a_flavor(app: RunningApp, ann: TestClient, admin: TestClient, server: Server) -> None:
    app.core.secrets.set("grobid.grobid", app.core.access.find_user("admin"), "secret")
    server.answers = [lambda: httpx2.Response(200, text=tei())]
    assert read(ann, "grobid-standard")["result"]["found"] == 1
    [(path, content, headers)] = server.requests
    assert path == "/api/processReferences"
    assert 'name="flavor"' not in content
    assert headers["Authorization"] == "Bearer secret"


def test_unknown_flavor(ann: TestClient, admin: TestClient, server: Server) -> None:
    server.answers = [lambda: httpx2.Response(200, text=tei("null"))]
    problems = read(ann, "grobid-article-footnotes-refs")["result"]["problems"]
    assert any("does not know the flavor" in problem for problem in problems)


def test_busy_server(ann: TestClient, admin: TestClient, server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    [module] = [each for name, each in sys.modules.items() if name == "bibliograph_plugins.grobid.instance"]
    monkeypatch.setattr(module, "PAUSE", 0.0)
    server.answers = [lambda: httpx2.Response(503), lambda: httpx2.Response(200, text=tei())]
    assert read(ann, "grobid-standard")["result"]["found"] == 1
    assert len(server.requests) == 2


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (httpx2.Response(500, text="[NO_BLOCKS] PDF parsing resulted in empty content"), "recognize the text"),
        (httpx2.Response(500, text="[TOO_MANY_TOKENS] The document is too long"), "TOO_MANY_TOKENS"),
        (httpx2.Response(401), "key"),
        (httpx2.Response(200, text="no TEI"), "cannot be read"),
    ],
)
def test_errors(ann: TestClient, admin: TestClient, server: Server, answer: httpx2.Response, message: str) -> None:
    server.answers = [lambda: answer]
    job = read(ann, "grobid-standard")
    assert job["status"] == "error"
    assert message in job["error"]["message"]


def test_nothing_found(ann: TestClient, admin: TestClient, server: Server) -> None:
    server.answers = [lambda: httpx2.Response(204)]
    result = read(ann, "grobid-standard")["result"]
    assert (result["found"], result["problems"]) == (0, ["No references were found"])
