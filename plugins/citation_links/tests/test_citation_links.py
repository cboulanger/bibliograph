from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

ITEMS = "/api/v1/plugins/references/libraries"
CITATIONS = "/api/v1/plugins/citation_links/libraries"
CITO = "http://purl.org/spar/cito/"
CITES = f"{CITO}cites"
EVIDENCE = f"{CITO}citesAsEvidence"
RELATED = "http://purl.org/dc/elements/1.1/relation"

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", plugin_dirs=directories)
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


def item(key: str, title: str, year: str, *statements: Json) -> Json:
    return {"key": key, "type": "book", "fields": {"title": title, "date": year}, "statements": list(statements)}


def to(target: str, predicate: str = CITES, kind: str = "item") -> Json:
    return {"predicate": predicate, "kind": kind, "object": target}


def save(client: TestClient, library: str, *items: Json) -> None:
    response = client.post(f"{ITEMS}/{library}/items", json=list(items))
    assert [result["status"] for result in response.json()] == ["saved"] * len(items), response.text


def ask(client: TestClient, library: str, key: str, what: str, **parameters: str | int | bool) -> Json:
    response = client.get(f"{CITATIONS}/{library}/items/{key}/{what}", params=parameters)
    assert response.status_code == 200, response.text
    result: Json = response.json()
    return result


def titles(page: Json) -> list[str]:
    return [each["target"]["title"] if each["target"] else each["address"] for each in page["items"]]


@pytest.mark.parametrize("library", ["local", "remote"])
def test_both_lists(ann: TestClient, library: str) -> None:
    doi = "https://doi.org/10.5555/x"
    citing = item(
        "A", "One", "1999", to("B"), to(f"{library}/B", EVIDENCE), to("C", RELATED), to("GONE"), to(doi, kind="iri")
    )
    save(ann, library, citing, item("B", "Two", "1990"), item("C", "Three", "1980"))
    assert ask(ann, library, "A", "numbers") == {"citing": 3, "cited_by": 0}
    assert ask(ann, library, "B", "numbers") == {"citing": 0, "cited_by": 1}
    assert ask(ann, library, "C", "numbers") == {"citing": 0, "cited_by": 0}, "Related, but not cited"

    page = ask(ann, library, "A", "citing", sort="title")
    assert page["total"] == 3
    by_key = {(each["target"] or {}).get("key", ""): each for each in page["items"]}
    assert by_key["B"]["predicates"] == [CITES, EVIDENCE], "One publication, although it is cited in two ways"
    assert by_key["GONE"]["target"]["state"] == "missing"
    assert by_key[""]["address"] == doi
    assert page["labels"][CITES]["en"] == "cites"

    page = ask(ann, library, "B", "cited-by")
    assert titles(page) == ["One"]
    assert page["labels"][CITES]["en"] == "is cited by"


def test_parts_of_a_list(ann: TestClient) -> None:
    numbers = range(1, 6)
    others = [item(f"I{number}", f"Title {number}", str(2000 - number)) for number in numbers]
    save(ann, "local", item("A", "One", "1999", *(to(f"I{number}") for number in numbers)), *others)
    page = ask(ann, "local", "A", "citing", sort="year", offset=1, limit=2)
    assert (page["total"], titles(page)) == (5, ["Title 4", "Title 3"])
    page = ask(ann, "local", "A", "citing", sort="title", descending=True, limit=1)
    assert titles(page) == ["Title 5"]
    page = ask(ann, "local", "A", "citing", search="TITLE 1997")
    assert (page["total"], titles(page)) == (1, ["Title 3"])


def test_other_libraries(app: RunningApp, ann: TestClient) -> None:
    bob = app.add_user("bob", "secret", Right.EDIT)
    save(bob, "secret", item("S", "Secret", "1999", to("local/A")))
    save(ann, "remote", item("R", "Remote", "1999", to("local/A")))
    save(ann, "local", item("A", "One", "1999", to("remote/R"), to("secret/S")))
    page = ask(ann, "local", "A", "cited-by")
    assert [each["target"]["library_name"] for each in page["items"]] == ["Remote"], "Nothing about the secret library"
    assert ask(ann, "local", "A", "numbers")["cited_by"] == 1
    states = {each["target"]["state"] for each in ask(ann, "local", "A", "citing")["items"]}
    assert states == {"known", "hidden"}
    assert ann.get(f"{CITATIONS}/secret/items/S/citing").status_code == 404
    assert ann.get(f"{CITATIONS}/local/items/GONE/citing").status_code == 404
