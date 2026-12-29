import time
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

ITEMS = "/api/v1/plugins/references/libraries"
RELATIONS = "/api/v1/plugins/relations"
CITES = "http://purl.org/spar/cito/cites"
SUBJECT = "http://purl.org/dc/terms/subject"
GND = "https://d-nb.info/gnd/118540238"
YEAR = "http://www.w3.org/2001/XMLSchema#gYear"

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


def item(key: str, title: str, *statements: Json) -> Json:
    creators = [{"role": "author", "family": f"Author of {title}"}]
    return {
        "key": key,
        "type": "book",
        "fields": {"title": title, "date": "May 1999"},
        "creators": creators,
        "statements": list(statements),
    }


def to_item(target: str, predicate: str = CITES, **more: Any) -> Json:
    return {"predicate": predicate, "kind": "item", "object": target, **more}


def save(client: TestClient, library: str, *items: Json) -> None:
    response = client.post(f"{ITEMS}/{library}/items", json=list(items))
    assert [result["status"] for result in response.json()] == ["saved"] * len(items), response.text


def links(client: TestClient, library: str, key: str) -> Json:
    response = client.get(f"{RELATIONS}/libraries/{library}/items/{key}/links")
    assert response.status_code == 200, response.text
    result: Json = response.json()
    return result


def test_vocabularies(ann: TestClient) -> None:
    vocabularies = ann.get(f"{RELATIONS}/vocabularies").json()
    terms = [term for vocabulary in vocabularies for term in vocabulary["terms"]]
    assert vocabularies[0]["terms"][0]["iri"] == "http://purl.org/dc/elements/1.1/relation", "As in Zotero"
    assert len({term["iri"] for term in terms}) == len(terms)
    assert all(
        term[kind][language]
        for term in terms
        for kind in ("labels", "inverse")
        for language in ("en", "de")
        if not (term["qualifies"] and kind == "inverse")
    )
    dates = {term["iri"] for term in terms if term["qualifies"] and term["is_date"]}
    assert dates == {"http://schema.org/startDate", "http://schema.org/endDate"}
    for vocabulary in vocabularies:
        assert all(term["iri"].startswith(vocabulary["namespace"]) for term in vocabulary["terms"])


@pytest.mark.parametrize("library", ["local", "remote"])
def test_both_ends(ann: TestClient, library: str) -> None:
    period = {"predicate": "http://schema.org/startDate", "kind": "text", "object": "1990", "datatype": YEAR}
    save(ann, library, item("A", "One", to_item("B", qualifiers=[period]), to_item("GONE")), item("B", "Two"))
    found = links(ann, library, "A")
    assert found["items"]["B"] == {
        "state": "known",
        "library": library,
        "library_name": "",
        "key": "B",
        "creators": "Author of Two",
        "year": "1999",
        "title": "Two",
        "label": "Author of Two (1999): Two",
    }
    assert found["items"]["GONE"]["state"] == "missing"
    assert found["incoming"] == []

    [incoming] = links(ann, library, "B")["incoming"]
    assert (incoming["source"]["key"], incoming["statement"]["predicate"]) == ("A", CITES)
    assert incoming["statement"]["qualifiers"][0]["object"] == "1990"
    version = ann.get(f"{ITEMS}/{library}/items/A").json()["version"]
    save(ann, library, {"key": "A", "version": version, "trashed": True})
    assert links(ann, library, "B")["incoming"] == []


@pytest.mark.parametrize(
    "related",
    [
        "http://purl.org/dc/elements/1.1/relation",
        "http://www.w3.org/2002/07/owl#sameAs",
        "http://www.w3.org/2002/07/owl#differentFrom",
    ],
)
def test_relations_at_both_ends_are_one(ann: TestClient, related: str) -> None:
    """Zotero writes at both ends that two items are related, and copying does the same for the original and the copy."""

    def to(key: str) -> Json:
        return {"predicate": related, "kind": "item", "object": key}

    save(ann, "local", item("A", "One", to("B"), to("C")), item("B", "Two", to("A")), item("C", "Three"))
    assert links(ann, "local", "A")["incoming"] == links(ann, "local", "B")["incoming"] == []
    assert len(links(ann, "local", "C")["incoming"]) == 1


def test_closed_kinds_are_only_counted(ann: TestClient) -> None:
    subject = {"predicate": SUBJECT, "kind": "iri", "object": GND}
    save(ann, "local", item("A", "One", to_item("B"), subject), item("B", "Two"), item("C", "Three", to_item("A")))
    url = f"{RELATIONS}/libraries/local/items/A/links"
    found = ann.get(url, params={"closed": [CITES, SUBJECT]}).json()
    assert (found["items"], found["incoming"], found["closed"]) == ({}, [], {CITES: 1})
    found = ann.get(url, params={"closed": [SUBJECT]}).json()
    assert (list(found["items"]), len(found["incoming"]), found["closed"]) == (["B"], 1, {})


def test_between_libraries(app: RunningApp, ann: TestClient) -> None:
    bob = app.add_user("bob", "secret", Right.EDIT)
    save(bob, "secret", item("S", "Secret", to_item("local/B")))
    save(ann, "remote", item("R", "Remote", to_item("local/B")))
    save(
        ann, "local", item("A", "One", to_item("remote/R"), to_item("secret/S"), to_item("nowhere/X")), item("B", "Two")
    )
    found = links(ann, "local", "A")["items"]
    assert (found["remote/R"]["label"], found["remote/R"]["library_name"]) == (
        "Author of Remote (1999): Remote",
        "Remote",
    )
    assert found["secret/S"] == found["nowhere/X"]
    assert (found["secret/S"]["state"], found["secret/S"]["label"]) == ("hidden", "")
    assert [each["source"]["key"] for each in links(ann, "local", "B")["incoming"]] == ["R"]
    assert ann.get(f"{RELATIONS}/libraries/secret/items/S/links").status_code == 404

    # A library that cannot be read at the moment does not hide the others
    app.core.libraries.add("broken", "Broken", "unknown")
    access = app.core.access
    access.set_library(access.find_project("local").id, "broken")
    assert [each["source"]["key"] for each in links(ann, "local", "B")["incoming"]] == ["R"]


def test_names_of_addresses(app: RunningApp, ann: TestClient) -> None:
    statement = {"predicate": SUBJECT, "kind": "iri", "object": GND}
    save(ann, "local", item("A", "One", statement, {**statement, "object": "http://example.org/x"}))
    ann.put(f"{ITEMS}/local/entities", json={"pid": GND, "kind": "person", "name": "Goethe"})
    assert links(ann, "local", "A")["names"] == {GND: "Goethe"}


def test_find_items(ann: TestClient) -> None:
    save(ann, "local", item("A", "One"), item("B", "Two"))

    def find(text: str) -> list[str]:
        found = ann.get(f"{RELATIONS}/libraries/local/found", params={"text": text}).json()
        return [target["label"] for target in found]

    assert find("two") == ["Author of Two (1999): Two"]
    assert len(find("")) == 2
    found = ann.get(f"{RELATIONS}/libraries/local/found", params={"keys": ["B", "GONE"]}).json()
    assert [target["key"] for target in found] == ["B"]


def test_incoming_links_are_found_quickly(ann: TestClient) -> None:
    items = [item(f"I{number}", str(number), to_item(f"I{(number + 1) % 1000}")) for number in range(1000)]
    save(ann, "local", *items)
    start = time.monotonic()
    assert len(links(ann, "local", "I5")["incoming"]) == 1
    assert time.monotonic() - start < 1
