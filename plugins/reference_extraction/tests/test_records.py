"""Looking up the references in databases."""

import sys
from pathlib import Path
from typing import Any

import httpx2
import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.plugin_settings import PluginSettings
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient
from sru_marc.testing import answer

from conftest import StartApp

from .test_reference_extraction import (
    ARTICLE,
    EHRLICH,
    HART,
    ITEMS,
    KINDS,
    PLUGIN,
    WEBER,
    Json,
    book,
    cited,
    entries,
    extract,
    finish,
    post,
    references,
    save,
)

SAME = "http://schema.org/sameAs"
DNB = "library_catalogs-dnb"


def record(doi: str, family: str, year: int, title: str, **more: Any) -> Json:
    """A work of Crossref."""
    parts = {"issued": {"date-parts": [[year]]}, "author": [{"family": family, "given": "X."}]}
    return {"DOI": doi, "type": "book", "title": [title], "publisher": "Oxford University Press", **parts, **more}


class Databases:
    """Crossref with some works, and the DNB, which has nothing."""

    def __init__(self) -> None:
        self.works: list[Json] = []
        self.requests: list[str] = []
        self.broken: set[str] = set()

    def respond(self, request: httpx2.Request) -> httpx2.Response:
        """Answer a request."""
        host, path = request.url.host, request.url.path
        self.requests.append(host)
        if host in self.broken:
            return httpx2.Response(500)
        if host != "api.crossref.org":
            return httpx2.Response(200, text=answer())
        if path != "/works":
            found = [work for work in self.works if path.endswith("/" + work["DOI"].replace("/", "%2F"))]
            found = found or [work for work in self.works if path.endswith("/" + work["DOI"])]
            return httpx2.Response(200, json={"message": found[0]}) if found else httpx2.Response(404)
        query = request.url.params["query.bibliographic"]
        found = [work for work in self.works if work["title"][0].casefold() in query.casefold()]
        return httpx2.Response(200, json={"message": {"total-results": 100_000, "items": found}})


def change_settings(app: RunningApp, plugin: str, values: Json) -> None:
    [settings] = [each for name, each in app.core.services.all(PluginSettings) if name == plugin]
    settings.change(values)


@pytest.fixture
def databases() -> Databases:
    return Databases()


@pytest.fixture
def app(start_app: StartApp, databases: Databases, monkeypatch: pytest.MonkeyPatch) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", "simulated_extractor", plugin_dirs=directories)
    monkeypatch.setattr(sys.modules["bibliograph_plugins.reference_extraction.searching"], "PAUSE", 0.01)
    monkeypatch.setattr(sys.modules["bibliograph_plugins.crossref"].Crossref, "pace", 0.0)
    for library, kind in (("local", "local"), ("remote", "remote"), ("other", "local")):
        app.core.libraries.add(library, library.title(), kind)
        app.core.access.set_library(app.core.access.add_project(library).id, library)
    app.core.web.answer_with(databases.respond)
    ticks = {"openalex": False, DNB: True, "library_catalogs-k10plus": False, "crossref": True}
    change_settings(app, "records", {"databases": {"own": [], "enabled": ticks, "order": ["crossref", DNB]}})
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    client = app.add_user("ann", "local", Right.EDIT)
    access = app.core.access
    for project in ("remote", "other"):
        access.set_member(access.find_project(project).id, access.find_user("ann").id, Right.EDIT)
    return client


def search(client: TestClient, library: str = "local", reference: int | None = None, key: str = "A") -> Json:
    job = finish(client, post(client, library, "searches", {"reference": reference}, key))
    assert job["status"] == "done", job
    result: Json = job["result"]
    return result


def suggested(client: TestClient, library: str, reference: Json) -> list[Json]:
    response = client.get(f"{PLUGIN}/{library}/items/A/references/{reference['id']}/records")
    assert response.status_code == 200, response.text
    found: list[Json] = response.json()
    return found


@KINDS
def test_certain_matches_give_references_their_data(ann: TestClient, databases: Databases, library: str) -> None:
    databases.works = [record("10.5555/hart", "Hart", 1961, "The Concept of Law")]
    save(ann, library, ARTICLE)
    extract(ann, library, HART, EHRLICH)
    assert [each["id"] for each in ann.get(f"{PLUGIN}/{library}/databases").json()] == ["crossref", DNB]
    assert {each["record"] for each in references(ann, library).values()} == {""}

    result = search(ann, library)
    assert result == {"searched": 2, "found": 1, "suggested": 0, "missing": 1, "problems": []}
    assert databases.requests.count("services.dnb.de") == 1, "Not asked when Crossref is certain"
    found = references(ann, library)
    assert found["Ehrlich"]["record"] == "missing"
    hart = next(each for name, each in found.items() if "Hart" in name)
    assert (hart["record"], hart["database"]) == ("found", "Crossref")
    assert hart["record_page"] == "https://doi.org/10.5555/hart"
    assert post(ann, library, "searches", {}).status_code == 400, "Everything is known"

    [key] = post(ann, library, "additions", {"references": [hart["id"]]}).json()["items"]
    item = ann.get(f"{ITEMS}/{library}/items/{key}").json()
    assert "Oxford University Press" in str(item["fields"])
    assert [each["object"] for each in item["statements"] if each["predicate"] == SAME] == [
        "https://api.crossref.org/works/10.5555/hart"
    ]


@KINDS
def test_users_decide_about_suggestions(ann: TestClient, databases: Databases, library: str) -> None:
    title = "Grundlegung der Soziologie des Rechts"
    databases.works = [record("10.5555/1989", "Ehrlich", 1989, title), record("10.5555/2022", "Ehrlich", 2022, title)]
    save(ann, library, ARTICLE)
    extract(ann, library, EHRLICH)
    assert search(ann, library)["suggested"] == 1
    [ehrlich] = references(ann, library).values()
    assert (ehrlich["record"], ehrlich["year"]) == ("suggested", "1913"), "Nothing has changed yet"
    first, second = suggested(ann, library, ehrlich)
    assert first["is_other_edition"]
    assert (first["database"], first["date"], first["page"]) == ("Crossref", "1989", "https://doi.org/10.5555/1989")

    choice = {"reference": ehrlich["id"], "address": first["address"]}
    assert post(ann, library, "records", choice).status_code == 204
    [chosen] = references(ann, library).values()
    assert (chosen["record"], chosen["year"], chosen["id"]) == ("found", "1989", ehrlich["id"])
    assert post(ann, library, "records", choice | {"address": "https://example.org"}).status_code == 404

    undo = {"reference": ehrlich["id"]}
    assert post(ann, library, "records/undo", undo).status_code == 204
    [back] = references(ann, library).values()
    assert back == ehrlich
    assert suggested(ann, library, ehrlich) == [second], "The first one was wrong"
    assert post(ann, library, "records/undo", undo).status_code == 404

    assert post(ann, library, "records", {"reference": ehrlich["id"]}).status_code == 204
    assert references(ann, library)["Ehrlich"]["record"] == "missing"
    assert search(ann, library, ehrlich["id"])["suggested"] == 0, "Decisions stay when the databases are asked again"


def test_decisions_count_for_all_libraries(app: RunningApp, ann: TestClient, databases: Databases) -> None:
    databases.works = [record("10.5555/1989", "Ehrlich", 1989, "Grundlegung der Soziologie des Rechts")]
    for library in ("local", "other"):
        save(ann, library, ARTICLE)
        extract(ann, library, EHRLICH)
    search(ann)
    [other] = references(ann, "other").values()
    [found] = suggested(ann, "other", other)
    assert post(ann, "other", "records", {"reference": other["id"], "address": found["address"]}).status_code == 204
    [here] = references(ann, "local").values()
    assert (here["record"], here["year"]) == ("found", "1989")


def test_references_that_are_the_same_record_become_one(app: RunningApp, ann: TestClient, databases: Databases) -> None:
    databases.works = [record("10.5555/hart", "Hart", 1961, "The Concept of Law")]
    save(ann, "local", ARTICLE, book("B", "Luhmann", "1972", "Rechtssoziologie"))
    extract(ann, "local", HART)
    # Another title and no identifier of the first one, so these are two entries at first
    extract(ann, "local", "##Hart|1961|Concept of Law|10.5555/hart|9", EHRLICH)
    extract(ann, "local", "##Hart|1961|Concept of Law|10.5555/hart|9", key="B")
    assert len(entries(app)) == 3
    assert search(ann)["found"] == 1
    [hart] = [each for each in _all(ann) if each["title"] != "Grundlegung der Soziologie des Rechts"]
    assert (hart["record"], sorted(hart["places"])) == ("found", ["5", "9"])
    [other] = references(ann, "local", "B").values()
    assert other["record"] == "found"
    assert len(entries(app)) == 2


def _all(client: TestClient) -> list[Json]:
    page = client.get("/api/v1/plugins/citation_links/libraries/local/items/A/citing").json()
    return [each["reference"] for each in page["items"]]


def test_a_database_that_does_not_answer(ann: TestClient, databases: Databases) -> None:
    databases.broken = {"api.crossref.org"}
    save(ann, "local", ARTICLE)
    more = [f"##Author{number}|19{number}|A book about the number {number}||" for number in range(10, 18)]
    extract(ann, "local", *more)
    result = search(ann)
    assert (result["searched"], result["missing"]) == (8, 0)
    assert len(result["problems"]) == 1
    assert "Crossref" in result["problems"][0]
    assert databases.requests.count("services.dnb.de") == 8, "The others are asked nevertheless"
    assert databases.requests.count("api.crossref.org") <= 14, "Given up"
    databases.broken = set()
    databases.requests.clear()
    assert search(ann)["missing"] == 8
    assert set(databases.requests) == {"api.crossref.org"}, "The answers of the other one are still known"


def test_what_is_looked_up(app: RunningApp, ann: TestClient, databases: Databases) -> None:
    save(ann, "local", ARTICLE, book("W", "Weber", "1922", "Wirtschaft", DOI="10.5555/weber"))
    result = extract(ann, "local", WEBER, "##|1900|A title without an author||")
    assert not databases.requests, "Nothing is sent before a user asks for it"
    assert result["search"] == ""
    assert [each["record"] for each in references(ann, "local").values()].count("unsearchable") == 1
    assert post(ann, "local", "searches", {}).status_code == 400, "The library has the other one"

    change_settings(app, "reference_extraction", {"find_records": True})
    result = extract(ann, "local", HART)
    assert finish(ann, httpx2.Response(200, json={"job": result["search"]}))["result"]["searched"] == 1

    ticks = {each: False for each in ("openalex", DNB, "library_catalogs-k10plus", "crossref")}
    change_settings(app, "records", {"databases": {"own": [], "enabled": ticks}})
    assert ann.get(f"{PLUGIN}/local/databases").json() == []
    assert extract(ann, "local", EHRLICH)["search"] == ""


def test_rights(app: RunningApp, ann: TestClient, databases: Databases) -> None:
    save(ann, "local", ARTICLE)
    extract(ann, "local", EHRLICH)
    bob = app.add_user("bob", "local", Right.VIEW)
    [ehrlich] = references(bob, "local").values()
    assert suggested(bob, "local", ehrlich) == []
    for route, body in (("searches", {}), ("records", {"reference": 1}), ("records/undo", {"reference": 1})):
        assert post(bob, "local", route, body).status_code == 403


def test_records_are_forgotten_with_their_references(app: RunningApp, ann: TestClient, databases: Databases) -> None:
    databases.works = [record("10.5555/hart", "Hart", 1961, "The Concept of Law")]
    save(ann, "local", ARTICLE)
    extract(ann, "local", HART)
    search(ann)
    [hart] = references(ann, "local").values()
    assert post(ann, "local", "removals", {"references": [hart["id"]]}).status_code == 204
    [own] = [each.id for each in app.core.libraries.list() if each.admin_only]
    with app.core.libraries.open(own).read() as connection:
        for table in ("searches", "records", "rejections"):
            assert not connection.execute(f"SELECT * FROM reference_extraction_{table}").fetchall()


def test_the_list_filters_and_sorts_by_records(ann: TestClient, databases: Databases) -> None:
    databases.works = [
        record("10.5555/hart", "Hart", 1961, "The Concept of Law"),
        record("10.5555/1989", "Ehrlich", 1989, "Grundlegung der Soziologie des Rechts"),
    ]
    save(ann, "local", ARTICLE)
    extract(ann, "local", HART, EHRLICH, "##Luhmann|1972|Rechtssoziologie||")
    search(ann)
    page = cited(ann, "local", sort="record")
    assert page["records"] == {"found": 1, "suggested": 1, "missing": 1}
    assert [each["reference"]["record"] for each in page["items"]] == ["suggested", "found", "missing"]
    page = cited(ann, "local", records=["suggested"])
    assert (page["total"], page["records"]) == (1, {"found": 1, "suggested": 1, "missing": 1})
