import time
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.plugin_settings import PluginSettings
from bibliograph.testing import RunningApp, simple_pdf
from fastapi.testclient import TestClient

from conftest import StartApp

PLUGIN = "/api/v1/plugins/reference_extraction/libraries"
ITEMS = "/api/v1/plugins/references/libraries"
CITATIONS = "/api/v1/plugins/citation_links/libraries"
CITES = "http://purl.org/spar/cito/cites"
SERVICE = "simulated_extractor"
KINDS = pytest.mark.parametrize("library", ["local", "remote"])
FILLING = (
    "This article has a text layer, and the text is long enough, so that nobody takes the document for a scanned one. "
)
EHRLICH = "##Ehrlich|1913|Grundlegung der Soziologie des Rechts||3"
WEBER = "##Weber|1922|Wirtschaft und Gesellschaft|10.5555/weber|4"
HART = "##Hart|1961|The Concept of Law||5"

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", "simulated_extractor", plugin_dirs=directories)
    for library, kind in (("local", "local"), ("remote", "remote"), ("secret", "local")):
        app.core.libraries.add(library, library.title(), kind)
        app.core.access.set_library(app.core.access.add_project(library).id, library)
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    client = app.add_user("ann", "local", Right.EDIT)
    access = app.core.access
    access.set_member(access.find_project("remote").id, access.find_user("ann").id, Right.EDIT)
    return client


def book(key: str, family: str, year: str, title: str, **fields: str) -> Json:
    creators = [{"role": "author", "family": family, "given": ""}]
    return {"key": key, "type": "book", "fields": {"title": title, "date": year, **fields}, "creators": creators}


ARTICLE = book("A", "Teubner", "1983", "Substantive and Reflexive Elements in Modern Law")


def save(client: TestClient, library: str, *items: Json) -> None:
    response = client.post(f"{ITEMS}/{library}/items", json=list(items))
    assert [result["status"] for result in response.json()] == ["saved"] * len(items), response.text


def finish(client: TestClient, response: Any) -> Json:
    assert response.status_code == 200, response.text
    for _ in range(400):
        job: Json = client.get(f"/api/v1/jobs/{response.json()['job']}").json()
        if job["status"] in ("done", "error", "cancelled"):
            return job
        time.sleep(0.02)
    raise AssertionError("The job does not end")


def send(client: TestClient, library: str, *references: str, key: str = "A", service: str = SERVICE) -> Any:
    return client.post(
        f"{PLUGIN}/{library}/items/{key}/pdfs",
        params={"service": service, "name": "article.pdf"},
        content=simple_pdf(FILLING + "".join(references)),
        headers={"Content-Type": "application/pdf"},
    )


def extract(client: TestClient, library: str, *references: str, key: str = "A") -> Json:
    job = finish(client, send(client, library, *references, key=key))
    assert job["status"] == "done", job
    result: Json = job["result"]
    return result


def cited(client: TestClient, library: str, key: str = "A", **parameters: Any) -> Json:
    response = client.get(f"{CITATIONS}/{library}/items/{key}/citing", params=parameters)
    assert response.status_code == 200, response.text
    page: Json = response.json()
    return page


def references(client: TestClient, library: str, key: str = "A") -> dict[str, Json]:
    """What was found, by the first author."""
    items = cited(client, library, key, sort="title")["items"]
    return {each["reference"]["creators"]: each["reference"] for each in items if each["reference"]}


def post(client: TestClient, library: str, what: str, body: Json, key: str = "A") -> Any:
    return client.post(f"{PLUGIN}/{library}/items/{key}/{what}", json=body)


def kept_library(app: RunningApp) -> str:
    [library] = [each.id for each in app.core.libraries.list() if each.admin_only]
    return library


def entries(app: RunningApp) -> list[str]:
    page = app.login("admin").get(f"{ITEMS}/{kept_library(app)}/items").json()
    return sorted(each["title"] for each in page["items"])


@KINDS
def test_keep_and_add(app: RunningApp, ann: TestClient, library: str) -> None:
    weber = book("W", "Weber", "1922", "Wirtschaft und Gesellschaft") | {"type": "journalArticle"}
    if library == "local":
        weber["fields"] = {"title": "Another title", "DOI": "10.5555/WEBER"}
    save(ann, library, ARTICLE, weber)
    assert [each["id"] for each in ann.get(f"{PLUGIN}/{library}/services").json()] == [SERVICE]
    assert not [each for each in app.core.libraries.list() if each.admin_only], "Created only when it is needed"
    result = extract(ann, library, EHRLICH, WEBER, HART, EHRLICH.replace("|3", "|12"))
    assert result == {"found": 4, "new": 3, "left_out": 0, "problems": [], "search": ""}
    if library == "remote":  # Its items have no identifiers, so the user has to say that this is the same publication
        decision = {"reference": references(ann, library)["Weber"]["id"], "key": "W", "is_same": True}
        assert post(ann, library, "decisions", decision).status_code == 204

    page = cited(ann, library, sort="title")
    assert page["total"] == 3
    assert page["states"] == {"known": 1, "unknown": 2}
    found = references(ann, library)
    assert found["Weber"]["state"] == "known"
    assert found["Weber"]["key"] == "W"
    assert page["known"] == [found["Weber"]["id"]]
    assert found["Ehrlich"]["places"] == ["3", "12"], "One publication that is cited twice"
    assert found["Ehrlich"]["text"].startswith("Ehrlich, Grundlegung")
    assert found["Ehrlich"]["service"] == "Simulated service"
    assert not ann.get(f"{ITEMS}/{library}/items/A").json()["statements"], "These are no relations yet"
    assert cited(ann, library, states=["known"])["total"] == 1

    wanted = [found["Weber"]["id"], found["Ehrlich"]["id"]]
    response = post(ann, library, "additions", {"references": wanted})
    added = response.json()
    assert (len(added["items"]), added["relations"], added["problems"]) == (1, 2, []), response.text
    item = ann.get(f"{ITEMS}/{library}/items/{added['items'][0]}").json()
    assert item["fields"]["title"] == "Grundlegung der Soziologie des Rechts"
    statements = ann.get(f"{ITEMS}/{library}/items/A").json()["statements"]
    assert {each["object"] for each in statements if each["predicate"] == CITES} == {"W", item["key"]}
    page = cited(ann, library)
    assert (page["total"], page["states"]) == (3, {"linked": 2, "unknown": 1})

    assert not page["known"]
    assert len(page["unknown"]) == 1
    again = post(ann, library, "additions", {"references": wanted}).json()
    assert again == {"items": [], "relations": 0, "problems": []}, "Nothing is added twice"
    files = ann.get(f"{ITEMS}/{library}/items/A/children").json()
    assert [each["fields"]["filename"] for each in files] == ["article.pdf"], "The library stores the PDF"
    assert files[0]["key"] in str(statements), "The relation says where it was found"
    assert extract(ann, library, EHRLICH, HART)["new"] == 0


@KINDS
def test_similar_items(ann: TestClient, library: str) -> None:
    save(ann, library, ARTICLE, book("H", "Hart", "1961", "The concept of law!"))
    extract(ann, library, HART)
    [hart] = references(ann, library).values()
    assert (hart["state"], hart["key"]) == ("similar", "H")
    result = post(ann, library, "additions", {"references": [hart["id"]]}).json()
    assert result["relations"] == 0
    assert "decide" in result["problems"][0]

    decision = {"reference": hart["id"], "key": "H", "is_same": False}
    assert post(ann, library, "decisions", decision).status_code == 204
    assert references(ann, library)["Hart"]["state"] == "unknown"
    assert post(ann, library, "decisions", {**decision, "is_same": True}).status_code == 204
    assert references(ann, library)["Hart"]["state"] == "known"
    page = ann.get(f"{CITATIONS}/{library}/items/H/cited-by").json()
    assert [each["target"]["key"] for each in page["items"]] == ["A"], "Known from the PDF, without a relation"
    assert ann.get(f"{CITATIONS}/{library}/items/H/numbers").json() == {"citing": 0, "cited_by": 1}
    assert post(ann, library, "decisions", {**decision, "key": "GONE"}).status_code == 404


def test_one_entry_for_all_libraries(app: RunningApp, ann: TestClient) -> None:
    bob = app.add_user("bob", "secret", Right.EDIT)
    save(ann, "local", ARTICLE, book("B", "Luhmann", "1972", "Rechtssoziologie"))
    save(bob, "secret", ARTICLE)
    extract(ann, "local", EHRLICH, HART)
    extract(ann, "local", EHRLICH, key="B")
    extract(bob, "secret", EHRLICH)
    assert entries(app) == ["Grundlegung der Soziologie des Rechts", "The Concept of Law"]
    save(ann, "local", book("E", "Ehrlich", "1913", "Grundlegung der Soziologie des Rechts"))
    [ehrlich] = [each for each in references(ann, "local").values() if each["creators"] == "Ehrlich"]
    decision = {"reference": ehrlich["id"], "key": "E", "is_same": True}
    assert post(ann, "local", "decisions", decision).status_code == 204
    page = ann.get(f"{CITATIONS}/local/items/E/cited-by").json()
    assert sorted(each["target"]["key"] for each in page["items"]) == ["A", "B"], "Nothing about the secret library"

    # The entry of a wrong reference disappears when nobody has it any more
    found = references(ann, "local")
    assert post(ann, "local", "removals", {"references": [found["Hart"]["id"]]}).status_code == 204
    assert entries(app) == ["Grundlegung der Soziologie des Rechts"]
    assert post(ann, "local", "removals", {"references": [found["Ehrlich"]["id"]]}).status_code == 204
    assert entries(app) == ["Grundlegung der Soziologie des Rechts"], "Others cite it"


def test_only_administrators_see_the_library(app: RunningApp, ann: TestClient) -> None:
    save(ann, "local", ARTICLE)
    extract(ann, "local", EHRLICH)
    kept = kept_library(app)
    assert ann.get(f"{ITEMS}/{kept}/items").status_code == 404
    assert app.login("admin").get(f"{ITEMS}/{kept}/items").status_code == 200


def test_the_article_itself_is_left_out(ann: TestClient) -> None:
    save(ann, "local", ARTICLE)
    itself = "##Teubner|1983|Substantive and Reflexive Elements in Modern Law||"
    assert extract(ann, "local", itself, EHRLICH)["found"] == 1


def test_keep_only_known_references(app: RunningApp, ann: TestClient) -> None:
    [settings] = [each for plugin, each in app.core.services.all(PluginSettings) if plugin == "reference_extraction"]
    settings.change({"keep_all": False})
    save(ann, "local", ARTICLE, book("H", "Hart", "1961", "The Concept of Law"))
    result = extract(ann, "local", EHRLICH, HART)
    assert (result["found"], result["new"], result["left_out"]) == (2, 1, 1)
    assert list(references(ann, "local")) == ["Hart"]


@KINDS
def test_attachment(ann: TestClient, library: str) -> None:
    save(ann, library, ARTICLE, book("B", "Luhmann", "1972", "Rechtssoziologie"))
    url = f"{ITEMS}/{library}/items/A/files"
    response = ann.post(url, params={"name": "a.pdf"}, content=simple_pdf(FILLING + EHRLICH))
    assert response.status_code == 200, response.text
    attachment = response.json()["key"]
    body = {"service": SERVICE, "attachment": attachment}
    job = finish(ann, post(ann, library, "extractions", body))
    assert job["result"]["new"] == 1, job
    assert post(ann, library, "extractions", body, key="B").status_code == 404, "It belongs to another item"

    [found] = references(ann, library).values()
    assert post(ann, library, "additions", {"references": [found["id"]]}).json()["relations"] == 1
    [statement] = ann.get(f"{ITEMS}/{library}/items/A").json()["statements"]
    assert attachment in str(statement), "The relation says where it was found"


def test_refused_files(ann: TestClient) -> None:
    save(ann, "local", ARTICLE)
    url = f"{PLUGIN}/local/items/A/pdfs"
    headers = {"Content-Type": "application/pdf"}

    def refuse(content: bytes, service: str = SERVICE) -> Json:
        response = ann.post(url, params={"service": service, "name": "article.pdf"}, content=content, headers=headers)
        assert response.status_code == 400, response.text
        error: Json = response.json()
        return error

    scan = refuse(simple_pdf("", ""))
    assert scan["code"] == "no_text_layer"
    assert "recognize the text" in scan["message"]
    [attached] = ann.get(f"{ITEMS}/local/items/A/children").json()
    assert scan["attachment"] == attached["key"], "Another plugin can recognize the text of the attachment"
    body = {"service": SERVICE, "attachment": attached["key"]}
    assert post(ann, "local", "extractions", body).json()["attachment"] == attached["key"]
    assert "cannot be read" in refuse(b"no PDF")["message"]
    assert "not available" in refuse(simple_pdf(FILLING), "other")["message"]


def test_damaged_text(ann: TestClient) -> None:
    save(ann, "local", ARTICLE)
    [problem] = extract(ann, "local", "l1n; e,x a#t b%3 q?w9 " * 40, EHRLICH)["problems"]
    assert "text of the PDF is damaged" in problem


def test_cancel(app: RunningApp, ann: TestClient) -> None:
    save(ann, "local", ARTICLE)
    started = send(ann, "local", "WAIT", EHRLICH)
    job = started.json()["job"]
    while ann.get(f"/api/v1/jobs/{job}").json()["status"] == "queued":
        time.sleep(0.02)
    assert ann.post(f"/api/v1/jobs/{job}/cancel").status_code == 200
    assert finish(ann, started)["status"] not in ("done", "queued", "running")
    time.sleep(0.2)
    assert cited(ann, "local")["total"] == 0, "Nothing is stored"
    assert not [each for each in app.core.libraries.list() if each.admin_only]


def test_rights(app: RunningApp, ann: TestClient) -> None:
    save(ann, "local", ARTICLE)
    extract(ann, "local", EHRLICH)
    bob = app.add_user("bob", "local", Right.VIEW)
    assert cited(bob, "local")["total"] == 1
    assert bob.get(f"{PLUGIN}/local/services").status_code == 403
    assert send(bob, "local", EHRLICH).status_code == 403
    assert post(bob, "local", "removals", {"references": [1]}).status_code == 403


def test_deleted_items(app: RunningApp, ann: TestClient) -> None:
    save(ann, "local", ARTICLE)
    extract(ann, "local", EHRLICH)
    version = ann.get(f"{ITEMS}/local/items/A").json()["version"]
    assert ann.post(f"{ITEMS}/local/deleted-items", json={"A": version}).status_code == 200
    for _ in range(100):
        with app.core.libraries.open(kept_library(app)).read() as connection:
            [[count]] = connection.execute("SELECT count(*) FROM reference_extraction_citations").fetchall()
        if not count:
            break
        time.sleep(0.02)
    assert count == 0
    assert entries(app) == ["Grundlegung der Soziologie des Rechts"], "The entries stay"
