import json
import socket
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.authority_facts import BORN, OCCUPATION, WORKPLACE, date_fact, node_fact
from bibliograph.config import ROOT
from bibliograph.library_api import Authorities, AuthorityRecord, EntityKind, NamesChanged, Statement
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

ITEMS = "/api/v1/plugins/references/libraries"
GRAPH = "/api/v1/plugins/graph"
SETTINGS = "/api/v1/plugins/access_admin/plugin-settings/graph"
BASE = "https://library.example.org"
# The simulated services do not know these, so that no names arrive while a test runs
GND = "https://d-nb.info/gnd/999999990"
ORCID = "https://orcid.org/0000-0009-9999-9999"
WIKIDATA = "http://www.wikidata.org/entity/Q999999999"
CITES = "http://purl.org/spar/cito/cites"

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", plugin_dirs=directories)
    for library, kind in (("books", "local"), ("other", "local"), ("remote", "remote"), ("secret", "local")):
        app.core.libraries.add(library, library.title(), kind)
        app.core.access.set_library(app.core.access.add_project(library).id, library)
    assert app.login("admin").put(SETTINGS, json={"base": BASE}).status_code < 300
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    client = app.add_user("ann", "books", Right.EDIT)
    for library in ("other", "remote"):
        project = app.core.access.find_project(library).id
        app.core.access.set_member(project, app.core.access.find_user("ann").id, Right.EDIT)
    return client


def person(*pids: str, family: str = "Goethe", given: str | None = "J. W.", role: str = "author") -> Json:
    return {"role": role, "family": family, "given": given, "pids": list(pids)}


def item(key: str, *creators: Json, **more: Any) -> Json:
    return {"key": key, "type": "book", "fields": {"title": key}, "creators": list(creators), **more}


def save(client: TestClient, library: str, *items: Json) -> None:
    versions = {}
    for each in items:
        found = client.get(f"{ITEMS}/{library}/items/{each['key']}")
        versions[each["key"]] = found.json()["version"] if found.status_code == 200 else 0
    changes = [{**each, "version": versions[each["key"]]} for each in items]
    response = client.post(f"{ITEMS}/{library}/items", json=changes)
    assert [result["status"] for result in response.json()] == ["saved"] * len(items), response.text


def ask(client: TestClient, text: str, *libraries: str) -> Json:
    response = client.post(f"{GRAPH}/queries", json={"text": text, "libraries": libraries or ["books"]})
    assert response.status_code == 200, response.text
    result: Json = response.json()
    return result


def rows(client: TestClient, text: str, *libraries: str) -> list[tuple[str, ...]]:
    return sorted(tuple(cell["text"] for cell in row) for row in ask(client, text, *libraries)["rows"])


def refused(client: TestClient, text: str, *libraries: str) -> str:
    response = client.post(f"{GRAPH}/queries", json={"text": text, "libraries": libraries or ["books"]})
    assert response.status_code in (400, 404), response.text
    message: str = response.json()["message"]
    return message


WORKS = f"SELECT ?title {{ ?who owl:sameAs? <{GND}> . ?item dcterms:creator ?who ; dcterms:title ?title }}"

# The model


@pytest.mark.parametrize("library", ["books", "remote"])
def test_one_node_for_each_person(ann: TestClient, library: str) -> None:
    save(ann, library, item("A", person(GND)), item("B", person(ORCID)), item("C", person()))
    count = "SELECT (COUNT(DISTINCT ?who) AS ?n) { ?item dcterms:creator ?who }"
    assert rows(ann, count, library) == [("3",)]
    save(ann, library, item("D", person(ORCID, GND, WIKIDATA)))
    assert rows(ann, count, library) == [("2",)]
    for pid in (GND, ORCID, WIKIDATA):
        assert rows(ann, WORKS.replace(GND, pid), library) == [("A",), ("B",), ("D",)]
    save(ann, library, item("D", person(ORCID)))  # Without the link, they are two again
    assert rows(ann, count, library) == [("3",)]
    assert rows(ann, WORKS, library) == [("A",)]


def test_what_is_said_about_authorship(ann: TestClient) -> None:
    creators = [person(GND), person(family="Smith", given="Al"), person(ORCID, role="contributor")]
    fields = {"title": "A", "publicationTitle": "J. Pots", "ISSN": "1234-5679", "date": "1998"}
    creators.append(person(family="Choir", given=None, role="reviewedAuthor"))
    save(ann, "books", {"key": "A", "type": "journalArticle", "fields": fields, "creators": creators})
    text = "SELECT ?as ?n ?name { <A> dcterms:creator ?who {| schema:name ?as ; schema:position ?n |} . ?who foaf:name ?name }"
    assert rows(ann, text) == [("Al Smith", "2", "Al Smith"), ("J. W. Goethe", "1", "J. W. Goethe")]
    assert rows(ann, "SELECT ?as { <A> dcterms:isPartOf <urn:issn:1234-5679> {| schema:name ?as |} }") == [("J. Pots",)]
    assert rows(ann, 'SELECT ?t { ?t dcterms:issued ?d FILTER(?d < "2000"^^xsd:gYear) }') == [(f"{BASE}/id/books/A",)]


def test_other_roles_have_a_name(ann: TestClient) -> None:
    save(ann, "books", {**item("A", person(GND, role="composer")), "type": "audioRecording"})
    assert rows(ann, "SELECT ?role { <A> dcterms:contributor ?who {| schema:roleName ?role |} }") == [("composer",)]


def test_relations_use_the_same_nodes(ann: TestClient) -> None:
    about = {"predicate": "http://purl.org/dc/terms/subject", "kind": "iri", "object": ORCID}
    page = {"predicate": "http://purl.org/spar/cito/x", "kind": "text", "object": "4"}
    cites = {"predicate": CITES, "kind": "item", "object": "A", "qualifiers": [page]}
    member = {"predicate": "http://schema.org/memberOf", "kind": "iri", "object": "https://ror.org/05dxps055"}
    statements = [about, cites, {**member, "subject": ORCID}]
    save(ann, "books", item("A", person(GND, ORCID)), item("B", person(GND), statements=statements))
    by_and_about = (
        f"SELECT ?by ?about {{ ?who owl:sameAs? <{ORCID}> . ?by dcterms:creator ?who . ?about dcterms:subject ?who }}"
    )
    books = f"{BASE}/id/books"
    assert rows(ann, by_and_about) == [(f"{books}/A", f"{books}/B"), (f"{books}/B", f"{books}/B")]
    assert rows(ann, "SELECT ?page { ?a cito:cites <A> {| <http://purl.org/spar/cito/x> ?page |} }") == [("4",)]
    assert rows(ann, "SELECT ?org { ?who schema:memberOf ?org ; owl:sameAs ?other }") == [
        ("https://ror.org/05dxps055",)
    ]
    save(ann, "books", item("B", statements=[]))
    assert (
        rows(
            ann,
            "SELECT * { { ?a cito:cites ?b } UNION { ?a schema:memberOf ?b } UNION { ?b rdf:reifies ?a FILTER(isTriple(?a) && PREDICATE(?a) = cito:cites) } }",
        )
        == []
    )


def test_what_authority_files_know(app: RunningApp, ann: TestClient) -> None:
    [(_, authorities)] = app.core.services.all(Authorities)
    save(ann, "books", item("A", person(GND)), item("B", person(ORCID)))
    assert rows(ann, f"SELECT ?name {{ <{GND}> foaf:name ?name }}") == [("J. W. Goethe",)]
    record = AuthorityRecord(pid=GND, kind=EntityKind.PERSON, name="Goethe, Johann", note="Poet", equivalents=[ORCID])
    authorities._records.put(record, complete=True)  # type: ignore[attr-defined]
    app.core.events.emit(NamesChanged(pids=(GND, ORCID)))
    text = f"SELECT ?name {{ <{GND}> foaf:name ?name ; a foaf:Person ; rdfs:comment 'Poet' }}"
    wait_for(lambda: rows(ann, text) == [("Goethe, Johann",)])
    # The authority file alone does not make them one
    assert rows(ann, WORKS) == [("A",)]
    assert rows(ann, f"SELECT ?other {{ <{GND}> skos:exactMatch ?other }}") == [(ORCID,)]
    own = {"pid": GND, "kind": "person", "name": "Our Goethe"}
    assert ann.put("/api/v1/plugins/authorities/libraries/books/names", json=own).status_code == 204
    assert rows(ann, f"SELECT ?name {{ <{GND}> skos:altLabel ?name }}") == [("Our Goethe",)]


def know(app: RunningApp, pid: str, name: str, facts: list[Statement], kind: EntityKind = EntityKind.PERSON) -> None:
    [(_, authorities)] = app.core.services.all(Authorities)
    record = AuthorityRecord(pid=pid, kind=kind, name=name, facts=facts)
    authorities._records.put(record, complete=True)  # type: ignore[attr-defined]
    app.core.events.emit(NamesChanged(pids=(pid,)))


def test_facts_from_authority_files(app: RunningApp, ann: TestClient) -> None:
    writer, weimar, other = (f"https://d-nb.info/gnd/99999999{number}" for number in (1, 2, 3))
    weimar_too = "https://sws.geonames.org/999999999/"
    know(app, GND, "Goethe", [*date_fact(BORN, "1749-08-28"), *node_fact(OCCUPATION, writer, "Writer")])
    know(app, WIKIDATA, "Goethe", [*date_fact(BORN, "1749-08-28"), *node_fact(WORKPLACE, weimar, "Weimar")])
    know(app, weimar, "Weimar (Thüringen)", [], EntityKind.PLACE)
    know(app, ORCID, "Smith", [*date_fact(BORN, "1950"), *node_fact(OCCUPATION, writer, "Writer")])
    place = {"fields": {"title": "A", "place": "Weimar"}, "pids": {"place": [weimar_too, weimar]}}
    save(ann, "books", {**item("A", person(WIKIDATA, GND)), **place})
    save(ann, "other", item("B", person(ORCID)))
    both = ("books", "other")
    # What two files say about one person is found once
    text = "SELECT ?who ?date { ?item dcterms:creator ?who . ?who schema:birthDate ?date }"
    wait_for(lambda: rows(ann, text) == [(WIKIDATA, "1749-08-28")])
    assert len(rows(ann, text, *both)) == 2
    assert rows(ann, f'{text[:-1]} FILTER(STR(?date) < "1900") }}', *both) == [(WIKIDATA, "1749-08-28")]
    # A place is the same node as in items, and has only the name from there
    text = "SELECT ?name { ?item relators:pup ?place . ?who schema:workLocation ?place . ?place rdfs:label ?name }"
    assert rows(ann, text) == [("Weimar (Thüringen)",)]
    # A profession is shared by two libraries, but no item mentions it
    text = "SELECT ?job (COUNT(DISTINCT ?who) AS ?n) { ?who schema:hasOccupation ?job } GROUP BY ?job"
    assert rows(ann, text, *both) == [(writer, "2")]
    [[job, _]] = ask(ann, text, *both)["rows"]
    assert (job["label"], job["address"], job["pids"]) == ("Writer", writer, [])
    # A file has corrected itself
    know(app, ORCID, "Smith", date_fact(BORN, "1951"))
    wait_for(lambda: rows(ann, "SELECT ?date { ?who schema:birthDate ?date }", "other") == [("1951",)])
    assert other not in str(ask(ann, "SELECT * { ?a ?b ?c }", *both))


def wait_for(condition: Callable[[], bool]) -> None:
    end = time.monotonic() + 10
    while not condition():
        assert time.monotonic() < end
        time.sleep(0.05)


def test_archive_and_license(app: RunningApp, ann: TestClient) -> None:
    archive = "https://ror.org/999999999"
    know(app, archive, "Federal Archive", [], EntityKind.ORGANIZATION)
    know(app, WIKIDATA, "Creative Commons Attribution", [], EntityKind.LICENSE)
    fields = {"title": "A", "archive": "Fed. Arch.", "rights": "CC BY"}
    save(ann, "books", item("A", fields=fields, pids={"archive": [archive], "rights": [WIKIDATA]}))
    save(ann, "books", item("B", fields={"title": "B", "archive": "Attic", "rights": "Ask the owner"}))
    held = "SELECT ?t ?name { ?a dcterms:title ?t ; relators:rps ?b . ?b foaf:name ?name } ORDER BY ?t"
    assert rows(ann, held) == [("A", "Federal Archive"), ("B", "Attic")]
    licensed = (
        "SELECT ?t ?name { ?a dcterms:title ?t ; dcterms:license ?b . ?b a dcterms:LicenseDocument ; rdfs:label ?name }"
    )
    assert rows(ann, licensed) == [("A", "Creative Commons Attribution")]
    assert rows(ann, "SELECT ?r { ?a dc:rights ?r } ORDER BY ?r") == [("Ask the owner",), ("CC BY",)]


def test_catalogs(app: RunningApp, ann: TestClient) -> None:
    know(app, WIKIDATA, "K10plus", [], EntityKind.CATALOG)

    def held(kind: str, catalog: str, number: str) -> Json:
        texts = {"http://schema.org/name": "K10+", "http://purl.org/dc/terms/identifier": number}
        qualifiers = [{"predicate": each, "kind": "text", "object": text} for each, text in texts.items()]
        predicate = "http://id.loc.gov/ontologies/bibframe/heldBy"
        return {"predicate": predicate, "kind": kind, "object": catalog, "qualifiers": qualifiers}

    save(ann, "books", item("A", statements=[held("iri", WIKIDATA, "A 1"), held("iri", WIKIDATA, "A 2")]))
    save(ann, "books", item("B", statements=[held("text", "Attic", "B 1")]))
    query = "SELECT ?name ?n { ?a bf:heldBy ?b {| dcterms:identifier ?n |} OPTIONAL { ?b foaf:name ?name } }"
    assert sorted(number for _, number in rows(ann, query)) == ["A 1", "A 2", "B 1"]
    assert rows(ann, "SELECT DISTINCT ?name { ?a bf:heldBy ?b . ?b a schema:DataCatalog ; foaf:name ?name }") == [
        ("K10plus",)
    ]


# Up to date


@pytest.mark.parametrize("library", ["books", "remote"])
def test_changes_arrive(ann: TestClient, library: str) -> None:
    everything = "SELECT (COUNT(*) AS ?n) { ?a ?b ?c }"
    assert rows(ann, everything, library) == [("0",)]
    publisher = {"fields": {"title": "A", "publisher": "Clay"}}
    save(ann, library, item("A", person(), person(GND), **publisher))
    assert rows(ann, "SELECT ?name { ?a dcterms:publisher ?b . ?b foaf:name ?name }", library) == [("Clay",)]
    save(ann, library, item("A", fields={"title": "New"}))
    assert ("New",) in rows(ann, "SELECT ?t { ?a dcterms:title ?t }", library)
    save(ann, library, {"key": "A", "trashed": True})
    assert rows(ann, everything, library) == [("0",)], "Nothing is left of an item"
    save(ann, library, {"key": "A", "trashed": False}, {"key": "N", "type": "note", "parent": "A"})
    assert rows(ann, "SELECT DISTINCT ?t { ?t dcterms:title 'New' }", library) != []


def test_deleted_library(app: RunningApp, ann: TestClient) -> None:
    save(ann, "other", item("A", person(GND)), item("B", person(GND)))
    assert len(rows(ann, WORKS, "other")) == 2
    app.core.libraries.delete("other")
    app.core.libraries.add("other", "Other", "local")
    app.core.access.set_library(app.core.access.find_project("other").id, "other")
    save(ann, "other", item("C", person(GND)))
    wait_for(lambda: rows(ann, WORKS, "other") == [("C",)])


def test_nothing_is_left_of_a_chapter(ann: TestClient) -> None:
    chapter = {"title": "A", "bookTitle": "Book", "series": "Series", "publisher": "Clay"}
    creators = [person(), person(role="editor"), person(role="bookAuthor"), person(role="seriesEditor")]
    save(ann, "books", {"key": "A", "type": "bookSection", "fields": chapter, "creators": creators})
    above = "SELECT ?t { <A> dcterms:isPartOf+ ?b . ?b dcterms:title ?t }"
    assert rows(ann, above) == [("Book",), ("Series",)]
    save(ann, "books", {"key": "A", "trashed": True})
    assert rows(ann, "SELECT (COUNT(*) AS ?n) { ?a ?b ?c }") == [("0",)]


# Several libraries


def test_paths_through_libraries(ann: TestClient) -> None:
    cites = {"predicate": CITES, "kind": "item", "object": "other/B"}
    save(ann, "books", item("A", person(GND), statements=[cites]))
    save(ann, "other", item("B", person(GND)), item("A", person(family="Smith")))
    cited = "SELECT ?a ?name { ?a cito:cites ?b . ?b dcterms:creator ?who . ?who foaf:name ?name }"
    assert rows(ann, cited) == []
    assert rows(ann, cited, "books", "other") == [(f"{BASE}/id/books/A", "J. W. Goethe")], "Found once"
    names = "SELECT ?name { ?item dcterms:creator ?who . ?who foaf:name ?name }"
    assert len(rows(ann, names, "books", "other")) == 3
    where = "SELECT ?g ?title { GRAPH ?g { ?item dcterms:title ?title } }"
    assert rows(ann, where, "books") == [(f"{BASE}/id/books/", "A")]
    assert len(rows(ann, where, "books", "other")) == 3


def test_rights(app: RunningApp, ann: TestClient) -> None:
    bob = app.add_user("bob", "secret", Right.EDIT)
    save(bob, "secret", item("S", person(GND)))
    assert rows(bob, WORKS, "secret") == [("S",)]
    assert "no such library" in refused(ann, WORKS, "books", "secret")
    secret = f"<{BASE}/id/secret/>"
    for text in (
        "SELECT * { GRAPH ?g { ?a ?b ?c } }",
        f"SELECT * {{ GRAPH {secret} {{ ?a ?b ?c }} }}",
        "SELECT * { GRAPH <urn:bibliograph:entries:secret> { ?a ?b ?c } }",
        "SELECT * { ?a ?b ?c }",
    ):
        assert rows(ann, text) == [], text
    for text in (
        f"SELECT * FROM {secret} {{ ?a ?b ?c }}",
        f"SELECT * FROM NAMED {secret} {{ GRAPH ?g {{ ?a ?b ?c }} }}",
    ):
        response = ann.post(f"{GRAPH}/queries", json={"text": text, "libraries": ["books"]})
        assert response.status_code == 400 or response.json()["rows"] == [], text
    assert app.client.post(f"{GRAPH}/queries", json={"text": WORKS, "libraries": ["books"]}).status_code == 401
    assert app.client.get(f"{GRAPH}/sparql", params={"query": WORKS, "library": "books"}).status_code == 401


# Limits


@pytest.fixture
def listener() -> Iterator[tuple[int, list[bytes]]]:
    server = socket.create_server(("127.0.0.1", 0))
    heard: list[bytes] = []

    def listen() -> None:
        try:
            while True:
                connection, _ = server.accept()
                heard.append(b"!")
                connection.close()
        except OSError:
            pass

    threading.Thread(target=listen, daemon=True).start()
    yield server.getsockname()[1], heard
    server.close()


def test_no_connections(ann: TestClient, listener: tuple[int, list[bytes]]) -> None:
    port, heard = listener
    message = refused(ann, f"SELECT * {{ SERVICE <http://127.0.0.1:{port}/> {{ ?a ?b ?c }} }}")
    assert "SERVICE" in message
    ask(ann, f"SELECT * {{ SERVICE SILENT <http://127.0.0.1:{port}/> {{ ?a ?b ?c }} }}")
    assert heard == []


def test_endless_queries_are_stopped(ann: TestClient) -> None:
    save(ann, "books", *(item(f"I{number}", person()) for number in range(60)))
    endless = "SELECT (COUNT(*) AS ?n) { ?a ?b ?c . ?d ?e ?f . ?g ?h ?i . ?j ?k ?l }"
    started = time.monotonic()
    assert "was stopped" in refused(ann, endless)
    assert time.monotonic() - started < 15
    assert rows(ann, "SELECT (COUNT(DISTINCT ?i) AS ?n) { ?i dcterms:title ?t }") == [("60",)]


def test_nothing_can_be_changed(ann: TestClient) -> None:
    save(ann, "books", item("A"))
    for text in ("DELETE WHERE { ?a ?b ?c }", "CLEAR ALL", "SELECT {"):
        assert "not valid SPARQL" in refused(ann, text)
    assert ask(ann, "ASK { ?a dcterms:title 'A' }")["rows"][0][0]["text"] == "true"


def test_the_first_results_of_many(ann: TestClient) -> None:
    save(ann, "books", *(item(f"I{number}") for number in range(30)))
    result = ask(ann, "SELECT * { ?a ?b ?c . ?d ?e ?f . ?g ?h ?i }")
    assert len(result["rows"]) == 10_000 and result["cut"]
    response = ann.get(
        f"{GRAPH}/sparql", params={"query": "SELECT * { ?a ?b ?c . ?d ?e ?f . ?g ?h ?i }", "library": "books"}
    )
    assert response.headers["x-results-cut"] == "true"


# Results


def test_cells(ann: TestClient) -> None:
    save(ann, "books", item("A", person(GND, ORCID), person()))
    [first, second] = ask(ann, "SELECT ?item ?who ?none { ?item dcterms:creator ?who } ORDER BY isBlank(?who)")["rows"]
    assert first[0] == {
        "text": f"{BASE}/id/books/A",
        "label": "A",
        "address": f"{BASE}/id/books/A",
        "pids": [],
        "library": "books",
        "key": "A",
    }
    assert (first[1]["address"], first[1]["label"], first[1]["key"]) == (GND, "J. W. Goethe", "")
    assert first[1]["pids"] == [GND, ORCID]
    [[role]] = ask(ann, "SELECT DISTINCT ?role { ?item ?role ?who . ?who a foaf:Person }")["rows"]
    assert (role["label"], role["pids"]) == ("dcterms:creator", [])
    assert (second[1]["address"], second[1]["label"]) == ("", "J. W. Goethe") and second[2]["text"] == ""


def test_triples(ann: TestClient) -> None:
    save(ann, "books", item("A", person(GND)))
    result = ask(ann, "CONSTRUCT { ?a foaf:made ?b } { ?b dcterms:creator ?a }")
    assert "foaf:made" in result["turtle"] and result["turtle"].count("@prefix") == 1


def test_protocol(ann: TestClient) -> None:
    save(ann, "books", item("A", person(GND)))
    query = "SELECT ?item ?missing { ?item dcterms:creator ?who }"
    address = f"{GRAPH}/sparql"
    results = [
        ann.get(address, params={"query": query, "library": "books"}),
        ann.post(address, data={"query": query, "library": ["books", "other"]}),
        ann.post(
            address, params={"library": "books"}, content=query, headers={"content-type": "application/sparql-query"}
        ),
    ]
    for response in results:
        assert response.status_code == 200, response.text
        assert response.headers["content-type"] == "application/sparql-results+json"
        found = {
            "head": {"vars": ["item", "missing"]},
            "results": {"bindings": [{"item": {"type": "uri", "value": f"{BASE}/id/books/A"}}]},
        }
        assert response.json() == found
    csv = ann.get(address, params={"query": query, "library": "books"}, headers={"accept": "text/csv"})
    assert csv.text == f"item,missing\r\n{BASE}/id/books/A,\r\n"
    asked = ann.get(address, params={"query": "ASK { ?a ?b ?c }", "library": "books"}, headers={"accept": "text/csv"})
    assert json.loads(asked.text) == {"head": {}, "boolean": True}
    describe = {"query": "DESCRIBE <A>", "library": "books"}
    assert ann.get(address, params=describe).headers["content-type"].startswith("text/turtle")
    assert ann.get(address, params=describe, headers={"accept": "application/n-triples"}).text.startswith("<https")
    for wrong in ({"query": query}, {"library": "books"}, {"query": [query, query], "library": "books"}):
        assert ann.get(address, params=wrong).status_code == 400, wrong
    assert ann.post(address, data={"update": "CLEAR ALL", "library": "books"}).status_code == 400
    assert ann.get(address, params={"query": query, "library": "secret"}).status_code == 404


def test_no_queries_without_addresses(app: RunningApp, ann: TestClient) -> None:
    assert app.login("admin").put(SETTINGS, json={"base": ""}).status_code < 300
    assert "base address" in refused(ann, WORKS)
