import json
import time
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient
from pyoxigraph import RdfFormat, Store, parse

from conftest import StartApp

ITEMS = "/api/v1/plugins/references/libraries"
GRAPH = "/api/v1/plugins/graph/libraries"
SETTINGS = "/api/v1/plugins/access_admin/plugin-settings/graph"
BASE = "https://library.example.org"
CITES = "http://purl.org/spar/cito/cites"
SUBJECT = "http://purl.org/dc/terms/subject"
START = "http://schema.org/startDate"
YEAR = "http://www.w3.org/2001/XMLSchema#gYear"
ORCID = "https://orcid.org/0000-0002-1825-0097"
GND = "https://d-nb.info/gnd/118540238"
ARCHIVE = "https://ror.org/999999999"
LICENSE = "http://www.wikidata.org/entity/Q999999998"
LANGUAGE = "http://www.wikidata.org/entity/Q999999997"

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", plugin_dirs=directories)
    for library in ("books", "other", "secret"):
        app.core.libraries.add(library, library.title(), "local")
        app.core.access.set_library(app.core.access.add_project(library).id, library)
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    client = app.add_user("ann", "books", Right.EDIT)
    app.core.access.set_member(
        app.core.access.find_project("other").id, app.core.access.find_user("ann").id, Right.VIEW
    )
    return client


def configure(app: RunningApp, **values: str) -> Any:
    return app.login("admin").put(SETTINGS, json=values)


@pytest.fixture
def base(app: RunningApp) -> None:
    assert configure(app, base=f"{BASE}/").status_code < 300


def save(client: TestClient, library: str, *items: Json) -> None:
    response = client.post(f"{ITEMS}/{library}/items", json=list(items))
    assert [result["status"] for result in response.json()] == ["saved"] * len(items), response.text


ARTICLE: Json = {
    "key": "A",
    "type": "journalArticle",
    "fields": {
        "title": 'Theory of "cracked" pots',
        "publicationTitle": "Pots",
        "ISSN": "1234-5679",
        "date": "2001-05",
        "volume": "3",
        "DOI": "https://doi.org/10.1000/182",
        "url": "https://example.org/a[1]",
        "place": "Berlin",
        "publisher": "Clay",
        "archive": "Pot Archive",
        "rights": "CC BY 4.0",
        "language": "en",
    },
    "pids": {"archive": [ARCHIVE], "rights": [LICENSE], "language": [LANGUAGE]},
    "creators": [
        {"role": "author", "family": "Carberry", "given": "Josiah", "pids": [ORCID, GND]},
        {"role": "author", "family": "Pot Society"},
        {"role": "translator", "family": "Smith", "given": "Jane"},
        {"role": "reviewedAuthor", "family": "Nobody"},
    ],
    "tags": ["pots"],
}

RELATIONS: Json = {
    "key": "R",
    "type": "book",
    "fields": {"title": "Related"},
    "statements": [
        {"predicate": CITES, "kind": "item", "object": "A"},
        {"predicate": CITES, "kind": "item", "object": "other/B"},
        {"predicate": SUBJECT, "kind": "iri", "object": GND},
        {"predicate": "http://example.org/onto#motto", "kind": "text", "object": 'Say "no"\n\\ yes', "language": "en"},
        {
            "predicate": CITES,
            "kind": "item",
            "object": "C",
            "qualifiers": [{"predicate": START, "kind": "text", "object": "1990", "datatype": YEAR}],
        },
        {
            "predicate": CITES,
            "kind": "item",
            "object": "C",
            "qualifiers": [{"predicate": START, "kind": "text", "object": "2001", "datatype": YEAR}],
        },
        {
            "predicate": "http://schema.org/memberOf",
            "kind": "iri",
            "object": "https://ror.org/05dxps055",
            "subject": ORCID,
        },
    ],
}


def exported(client: TestClient, format: str, library: str = "books") -> str:
    response = client.post(f"/api/v1/plugins/import_export/libraries/{library}/exports", json={"format": format})
    assert response.status_code == 200, response.text
    text: str = response.json()["text"]
    return text


def store_of(text: str, format: RdfFormat) -> Store:
    store = Store()
    store.extend(parse(text, format))
    return store


PREFIXES = "PREFIX dcterms: <http://purl.org/dc/terms/> PREFIX bibo: <http://purl.org/ontology/bibo/> PREFIX foaf: <http://xmlns.com/foaf/0.1/> PREFIX owl: <http://www.w3.org/2002/07/owl#> PREFIX cito: <http://purl.org/spar/cito/> PREFIX schema: <http://schema.org/> PREFIX relators: <http://id.loc.gov/vocabulary/relators/> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>"


def ask(store: Store, pattern: str) -> bool:
    return bool(store.query(f"{PREFIXES} ASK {{ {pattern} }}"))


@pytest.mark.usefixtures("base")
@pytest.mark.parametrize("format", ["turtle", "jsonld"])
def test_export(ann: TestClient, format: str) -> None:
    save(ann, "books", ARTICLE, RELATIONS)
    store = store_of(exported(ann, format), RdfFormat.TURTLE if format == "turtle" else RdfFormat.JSON_LD)
    article = f"<{BASE}/id/books/A>"
    book = f"<{BASE}/id/books/R>"
    for pattern in (
        f'{article} a bibo:AcademicArticle ; dcterms:title "Theory of \\"cracked\\" pots" ; bibo:doi "10.1000/182"',
        f'{article} dcterms:issued "2001-05"^^<http://www.w3.org/2001/XMLSchema#gYearMonth>',
        f'{article} dcterms:isPartOf <urn:issn:1234-5679> . <urn:issn:1234-5679> a bibo:Journal ; dcterms:title "Pots"',
        f"{article} foaf:page <https://example.org/a%5B1%5D>",
        f"{article} <http://schema.org/sameAs> <https://doi.org/10.1000/182>",
        f'{article} dcterms:creator <{GND}> . <{GND}> owl:sameAs <{ORCID}> ; foaf:name "Josiah Carberry"',
        f'{article} relators:rps <{ARCHIVE}> . <{ARCHIVE}> a foaf:Organization ; foaf:name "Pot Archive"',
        f'{article} dcterms:license <{LICENSE}> . <{LICENSE}> a dcterms:LicenseDocument ; rdfs:label "CC BY 4.0"',
        f'{article} <http://purl.org/dc/elements/1.1/rights> "CC BY 4.0"',
        f'{article} dcterms:language <{LANGUAGE}> . <{LANGUAGE}> a dcterms:LinguisticSystem ; rdfs:label "en"',
        f'{article} <http://purl.org/dc/elements/1.1/language> "en"',
        f'{article} bibo:translator [ foaf:familyName "Smith" ]',
        f'{article} bibo:authorList/rdf:first <{GND}> ; bibo:authorList/rdf:rest/rdf:first [ foaf:name "Pot Society" ]',
        f"{book} cito:cites {article}, <{BASE}/id/other/B> ; dcterms:subject <{GND}>",
        f"{book} cito:cites <{BASE}/id/books/C>",
        f'{book} <http://example.org/onto#motto> "Say \\"no\\"\\n\\\\ yes"@en',
        f"<{ORCID}> schema:memberOf <https://ror.org/05dxps055>",
    ):
        assert ask(store, pattern), pattern
    assert not ask(store, '?agent foaf:name "Nobody"')
    period = (
        f"?id rdf:reifies <<( {book} cito:cites <{BASE}/id/books/C> )>> ; schema:startDate ?start"
        if format == "turtle"
        else f"?id a rdf:Statement ; rdf:subject {book} ; rdf:object <{BASE}/id/books/C> ; schema:startDate ?start"
    )
    found = store.query(f"{PREFIXES} SELECT ?start {{ {period} }}")
    assert sorted(row["start"].value for row in found) == ["1990", "2001"]  # type: ignore[union-attr]


def test_turtle_for_old_programs(app: RunningApp, ann: TestClient) -> None:
    configure(app, base=BASE, qualifiers="rdf11")
    save(ann, "books", RELATIONS)
    text = exported(ann, "turtle")
    assert "{|" not in text and "~" not in text
    assert ask(store_of(text, RdfFormat.TURTLE), "?id a rdf:Statement ; schema:startDate ?start")


def test_every_type_can_be_written(app: RunningApp, ann: TestClient, base: None) -> None:
    schema = ann.get(f"{ITEMS}/books").json()["schema"]
    items = [
        {
            "key": f"T{number}",
            "type": name,
            "fields": {field: f"{field} <\\>" for field in info["fields"]},
            "creators": [{"role": role, "family": role} for role in info["creators"]],
        }
        for number, (name, info) in enumerate(schema["types"].items())
        if name not in ("note", "attachment")
    ]
    save(ann, "books", *items)
    for format, reader in (("turtle", RdfFormat.TURTLE), ("jsonld", RdfFormat.JSON_LD)):
        store = store_of(exported(ann, format), reader)
        found = store.query(
            f"{PREFIXES} SELECT DISTINCT ?item {{ ?item dcterms:title ?title ; a ?type ; dcterms:issued ?d }}"
        )
        assert len(list(found)) >= len(items) - 3  # type: ignore[arg-type]


def test_authors_with_the_same_name_stay_apart(ann: TestClient, base: None) -> None:
    authors = [{"role": "author", "family": "Smith", "given": "Jane"}]
    save(ann, "books", *({"key": key, "type": "book", "creators": authors} for key in ("X", "Y")))
    store = store_of(exported(ann, "turtle"), RdfFormat.TURTLE)
    assert not ask(store, "?one dcterms:creator ?who . ?two dcterms:creator ?who FILTER(?one != ?two)")


def test_no_address_without_the_setting(app: RunningApp, ann: TestClient) -> None:
    save(ann, "books", ARTICLE)
    response = ann.post("/api/v1/plugins/import_export/libraries/books/exports", json={"format": "turtle"})
    assert response.status_code == 400 and "base address" in response.json()["message"]
    for wrong in ("library.example.org", "https://", "https://example.org/?a", "javascript:alert(1)"):
        assert configure(app, base=wrong).status_code == 400, wrong


def test_formats_are_only_for_export(ann: TestClient) -> None:
    formats = {each["id"]: each["can_read"] for each in ann.get("/api/v1/plugins/import_export/formats").json()}
    assert formats["bibtex"] and not formats["turtle"] and not formats["jsonld"]
    file = {"name": "a.ttl", "text": "<a> <b> <c> ."}
    assert ann.post("/api/v1/plugins/import_export/libraries/books/imports", json=file).status_code == 400


@pytest.mark.parametrize(
    ("accept", "target"),
    [
        ("text/html,application/xhtml+xml,*/*;q=0.8", "../../#item=books/A"),
        ("", "../../#item=books/A"),
        ("text/turtle", "../../api/v1/plugins/graph/libraries/books/items/A?format=turtle"),
        ("application/ld+json;q=0.9, */*", "../../api/v1/plugins/graph/libraries/books/items/A?format=jsonld"),
    ],
)
def test_address_of_an_item(app: RunningApp, accept: str, target: str) -> None:
    response = app.client.get("/id/books/A", headers={"Accept": accept}, follow_redirects=False)
    assert (response.status_code, response.headers["location"]) == (303, target)
    assert response.headers["vary"] == "Accept"


def test_address_respects_rights(app: RunningApp, ann: TestClient, base: None) -> None:
    save(ann, "books", ARTICLE)
    turtle = {"Accept": "text/turtle"}
    response = ann.get("/id/books/A", headers=turtle)
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/turtle")
    assert f"<{BASE}/id/books/A>" in response.text
    assert app.client.get("/id/books/A", headers=turtle).status_code == 401
    assert ann.get("/id/secret/A", headers=turtle).status_code == 404
    assert ann.get("/id/books/GONE", headers=turtle).status_code == 404
    assert ann.get("/id/books/a%0d%0ab", headers=turtle).status_code == 404


# Relations as text


def read(client: TestClient, text: str, key: str = "R") -> Any:
    return client.post(f"{GRAPH}/books/items/{key}/relations", json={"text": text})


def test_text_and_back(ann: TestClient) -> None:
    save(ann, "books", RELATIONS)
    text = ann.get(f"{GRAPH}/books/items/R/relations").json()["text"]
    assert "cito:cites <A>,\n" in text and "</other/B>" in text and "bibliograph:" not in text
    stored = ann.get(f"{ITEMS}/books/items/R").json()["statements"]
    returned = read(ann, text).json()

    def comparable(statements: list[Json]) -> list[str]:
        return sorted(json.dumps(each, sort_keys=True) for each in statements)

    assert comparable(returned) == comparable(stored)


def test_what_users_write(ann: TestClient, base: None) -> None:
    text = f"""<> cito:cites <A>, <{BASE}/id/other/B>, <{BASE}/id/books/C> ;
        dcterms:subject "Töpfe"@de, "plain", 5 .
    <> cito:likes <A> {{| schema:startDate "1990"^^xsd:gYear |}} ."""
    response = read(ann, text)
    assert response.status_code == 200, response.text
    statements = response.json()
    assert [each["object"] for each in statements] == ["A", "other/B", "C", "Töpfe", "plain", "5", "A"]
    assert statements[3]["language"] == "de" and not statements[4]["datatype"]
    assert statements[5]["datatype"].endswith("#integer")
    assert statements[6]["id"] == "" and statements[6]["qualifiers"][0]["object"] == "1990"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("<> cito:cites <A> .\n<> cito:cites .", "Line 2"),
        ("<> unknown:cites <A> .", "Line 1"),
        ("<> cito:cites [] .", "Nodes without an address"),
        ("[] cito:cites <A> .", "Nodes without an address"),
        ("<> cito:cites (<A> <B>) .", "Nodes without an address"),
        ("<> <cites> <A> .", "needs a prefix"),
        ("<A> cito:cites <B> .", "belong to that item"),
        ("<> cito:cites <a/b/c> .", "not the address of an item"),
        ("<urn:x:1> rdf:reifies <<( <> cito:cites <A> )>> ; cito:cites <B> .", "not in the text"),
        (f'<> cito:cites "{"x" * 2000}" .', "1000"),
    ],
)
def test_what_cannot_be_stored(ann: TestClient, text: str, message: str) -> None:
    response = read(ann, text)
    assert response.status_code == 400, response.text
    assert message in response.json()["message"]


def test_long_text_is_read_quickly(ann: TestClient) -> None:
    started = time.monotonic()
    assert read(ann, "<" * 900_000).status_code == 400
    assert read(ann, "<> cito:cites " + ", ".join(f"<K{number}>" for number in range(20_000)) + " .").status_code == 200
    assert time.monotonic() - started < 20


# Vocabularies

ONTOLOGY = """@prefix ex: <http://example.org/onto#> . @prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> . @prefix foaf: <http://xmlns.com/foaf/0.1/> .
ex:teaches a owl:ObjectProperty ; rdfs:label "teaches"@en, "lehrt"@de ; owl:inverseOf ex:taughtBy .
ex:taughtBy a owl:ObjectProperty ; rdfs:label "is taught by"@en .
ex:motto a owl:DatatypeProperty .
ex:Teacher a owl:Class ."""


def test_further_vocabularies(app: RunningApp, ann: TestClient) -> None:
    assert configure(app, vocabularies=ONTOLOGY).status_code < 300
    offered = {each["prefix"]: each for each in ann.get("/api/v1/plugins/relations/vocabularies").json()}
    assert offered["foaf"]["terms"] == []
    assert not any("#Object" in each["iri"] for each in offered["owl"]["terms"]), "Only what the ontology describes"
    teaches, taught, motto = offered["ex"]["terms"]
    assert teaches["labels"] == {"en": "teaches", "de": "lehrt"} and teaches["inverse"]["en"] == "is taught by"
    assert taught["inverse"]["de"] == "lehrt"
    assert (motto["labels"]["en"], motto["expects"]) == ("motto", "text")
    [statement] = read(ann, "<> ex:teaches foaf:x .").json()
    assert statement["object"] == "http://xmlns.com/foaf/0.1/x"
    response = configure(app, vocabularies="ex:teaches a")
    assert response.status_code == 400 and "Line 1" in response.json()["message"]
