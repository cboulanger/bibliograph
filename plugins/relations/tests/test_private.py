"""Private relations must not appear in anything that leaves Bibliograph."""

import time
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.library_api import ObjectKind, Qualifier, Statement
from bibliograph.private_predicates import CREATED_BY, PrivatePredicates
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

PLUGINS = "/api/v1/plugins"
ITEMS = f"{PLUGINS}/references/libraries"
SETTINGS = f"{PLUGINS}/access_admin/plugin-settings"
RATING = "https://example.org/internalRating"
REMARK = "https://example.org/internalRemark"
CITES = "http://purl.org/spar/cito/cites"
PAGES = "http://purl.org/ontology/bibo/pages"
SECRET = "strictly-confidential"

Json = dict[str, Any]

STATEMENTS: list[Json] = [
    {"predicate": RATING, "kind": "text", "object": SECRET},
    {"predicate": RATING, "kind": "iri", "object": f"https://example.org/{SECRET}"},
    {
        "predicate": CITES,
        "kind": "iri",
        "object": "https://doi.org/10.5/plain",
        "qualifiers": [{"predicate": REMARK, "kind": "text", "object": SECRET}],
    },
    {
        "predicate": CITES,
        "kind": "iri",
        "object": "https://doi.org/10.5/pages",
        "qualifiers": [
            {"predicate": PAGES, "kind": "text", "object": "4"},
            {"predicate": REMARK, "kind": "text", "object": SECRET},
        ],
    },
]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", "public_access", plugin_dirs=directories)
    for library in ("books", "other"):
        app.core.libraries.add(library, library.title(), "local")
        app.core.access.set_library(app.core.access.add_project(library).id, library)
    root = app.login("admin")
    for plugin, values in (
        ("graph", {"base": "https://library.example.org"}),
        ("relations", {"private": f"{RATING}\n<{REMARK}>"}),
    ):
        assert root.put(f"{SETTINGS}/{plugin}", json=values).status_code < 300
    return app


@pytest.fixture
def mia(app: RunningApp) -> TestClient:
    client = app.add_user("mia", "books", Right.MANAGE)
    access = app.core.access
    access.set_member(access.find_project("other").id, access.find_user("mia").id, Right.EDIT)
    item = {"key": "ITEM2222", "type": "book", "fields": {"title": "One"}, "statements": STATEMENTS}
    [result] = client.post(f"{ITEMS}/books/items", json=[item]).json()
    assert result["status"] == "saved", result
    return client


def test_members_see_them(mia: TestClient) -> None:
    item = mia.get(f"{ITEMS}/books/items/ITEM2222").json()
    assert str(item).count(SECRET) == len(STATEMENTS)
    assert SECRET in mia.get(f"{PLUGINS}/graph/libraries/books/items/ITEM2222/relations").text
    terms = mia.get(f"{PLUGINS}/relations/vocabularies").json()
    assert not any(term["is_private"] for vocabulary in terms for term in vocabulary["terms"])


def test_exports(app: RunningApp, mia: TestClient) -> None:
    formats = mia.get(f"{PLUGINS}/import_export/formats").json()
    ids = [each["id"] for each in formats]
    assert {"turtle", "jsonld"} <= set(ids)
    for each in ids:
        body = {"format": each, "items": ["ITEM2222"]}
        response = mia.post(f"{PLUGINS}/import_export/libraries/books/exports", json=body)
        if response.status_code == 400:
            continue  # A format that can only be read
        assert "One" in response.text and SECRET not in response.text, each
    for each in ("turtle", "jsonld"):
        response = mia.get(f"{PLUGINS}/graph/libraries/books/items/ITEM2222", params={"format": each})
        assert "10.5/pages" in response.text and SECRET not in response.text


def test_a_copy_in_another_library(mia: TestClient) -> None:
    body = {"library": "books", "items": ["ITEM2222"]}
    assert mia.post(f"{PLUGINS}/clipboard/libraries/other/copies", json=body).status_code == 200
    for _ in range(200):
        found = mia.get(f"{ITEMS}/other/items").json()["items"]
        if found:
            break
        time.sleep(0.05)
    copy = mia.get(f"{ITEMS}/other/items/{found[0]['key']}").json()
    assert SECRET not in str(copy)
    assert [len(each["qualifiers"]) for each in copy["statements"]] == [0, 1, 0], "The third one leads to the original"


def test_archive(app: RunningApp, mia: TestClient, tmp_path: Path) -> None:
    started = mia.post(f"{PLUGINS}/library_archive/libraries/books/exports").json()
    exports = app.core.settings.data_dir / "plugins" / "library_archive" / "exports"
    for _ in range(200):
        job = mia.get(f"/api/v1/jobs/{started['job']}").json()
        if job.get("result"):
            break
        time.sleep(0.05)
    assert job["result"]["private"] == len(STATEMENTS)
    [path] = [each for each in exports.rglob("*") if each.is_file()]
    with zipfile.ZipFile(BytesIO(path.read_bytes())) as archive:
        content = b"".join(archive.read(name) for name in archive.namelist())
    assert b"10.5/pages" in content and SECRET.encode() not in content


def test_public_libraries(app: RunningApp, mia: TestClient) -> None:
    url = f"{PLUGINS}/access_admin/library-settings/books/public_access"
    assert app.login("admin").put(url, json={"open": True}).status_code < 300
    visitor = TestClient(app.app)
    response = visitor.get(f"{ITEMS}/books/items/ITEM2222")
    assert response.status_code == 200 and "10.5/pages" in response.text
    assert SECRET not in response.text


QUERY = "SELECT ?value { { ?item ?p ?value } UNION { << ?a ?b ?c >> ?q ?value } UNION { ?value a ?type } }"


def ask(client: TestClient, query: str, *libraries: str, private: bool = False) -> Any:
    return client.post(f"{PLUGINS}/graph/queries", json={"text": query, "libraries": libraries, "private": private})


def test_queries(app: RunningApp, mia: TestClient) -> None:
    ann = app.add_user("ann", "books", Right.EDIT)
    everything = "SELECT ?s ?p ?o { ?s ?p ?o }"
    for client in (ann, mia):
        found = ask(client, everything, "books")
        assert "10.5/pages" in found.text and SECRET not in found.text
        assert "internalRe" not in found.text and "internalRating" not in found.text
    assert ask(ann, everything, "books", private=True).status_code == 403
    assert ask(mia, everything, "other", private=True).status_code == 403
    rating = f"SELECT ?value {{ <ITEM2222> <{RATING}> ?value }}"
    assert len(ask(mia, rating, "books", private=True).json()["rows"]) == 2
    remark = f"SELECT ?cited {{ <ITEM2222> cito:cites ?cited {{| <{REMARK}> ?remark |}} }}"
    assert len(ask(mia, remark, "books", private=True).json()["rows"]) == 2
    both = f"SELECT ?n {{ <ITEM2222> cito:cites ?cited {{| <{REMARK}> ?remark ; bibo:pages ?n |}} }}"
    assert [[cell["text"] for cell in row] for row in ask(mia, both, "books", private=True).json()["rows"]] == [["4"]]
    plain = "SELECT ?cited { <ITEM2222> cito:cites ?cited }"
    assert len(ask(mia, plain, "books", "other", private=True).json()["rows"]) == 2, "Nothing is found twice"

    # Administrators need access to the library, but no right to manage it
    root = app.login("admin")
    assert ask(root, rating, "books", private=True).status_code == 404
    access = app.core.access
    access.set_member(access.find_project("books").id, access.find_user("admin").id, Right.VIEW)
    assert len(ask(root, rating, "books", private=True).json()["rows"]) == 2


def test_programs(app: RunningApp, mia: TestClient) -> None:
    parameters = {"library": "books", "query": f"ASK {{ ?item <{RATING}> ?value }}"}
    url = f"{PLUGINS}/graph/sparql"
    assert mia.get(url, params=parameters).json()["boolean"] is False
    assert mia.get(url, params={**parameters, "private": "true"}).json()["boolean"] is True
    assert mia.post(url, data={**parameters, "private": "true"}).json()["boolean"] is True
    assert mia.get(url, params={**parameters, "private": "yes"}).status_code == 400
    ann = app.add_user("ann", "books", Right.EDIT)
    assert ann.get(url, params={**parameters, "private": "true"}).status_code == 403


def test_the_graph_follows_changes(app: RunningApp, mia: TestClient) -> None:
    count = f"SELECT ?v {{ {{ ?item <{RATING}> ?v }} UNION {{ ?about <{REMARK}> ?v }} }}"
    assert len(ask(mia, count, "books", private=True).json()["rows"]) == 4
    item = mia.get(f"{ITEMS}/books/items/ITEM2222").json()
    change = {"key": "ITEM2222", "version": item["version"], "statements": item["statements"][1:3]}
    assert mia.post(f"{ITEMS}/books/items", json=[change]).json()[0]["status"] == "saved"
    assert len(ask(mia, count, "books", private=True).json()["rows"]) == 2
    # An administrator decides otherwise
    assert app.login("admin").put(f"{SETTINGS}/relations", json={"private": REMARK}).status_code < 300
    assert len(ask(mia, count, "books").json()["rows"]) == 1


def test_settings(app: RunningApp) -> None:
    root = app.login("admin")
    for wrong in ("foaf:name", "internalRating", "https://example.org/a b", "cito:"):
        assert root.put(f"{SETTINGS}/relations", json={"private": wrong}).status_code == 400, wrong
    assert root.put(f"{SETTINGS}/relations", json={"private": "\ncito:cites\n"}).status_code < 300
    vocabularies = root.get(f"{PLUGINS}/relations/vocabularies").json()
    private = [term["iri"] for each in vocabularies for term in each["terms"] if term["is_private"]]
    assert private == [CITES]


def test_nobody_can_enter_who_created_an_item(mia: TestClient) -> None:
    forged = {"predicate": CREATED_BY, "kind": "iri", "object": "https://example.org/somebody"}
    for statement in (forged, {**STATEMENTS[2], "qualifiers": [forged]}):
        change = {"type": "book", "fields": {"title": "Two"}, "statements": [statement]}
        assert mia.post(f"{ITEMS}/books/items", json=[change]).json()[0]["status"] == "invalid"
    url = f"{PLUGINS}/graph/libraries/books/items/ITEM2222/relations"
    response = mia.post(url, json={"text": "<> bg:createdBy <https://example.org/somebody> ."})
    assert response.status_code == 400 and "itself" in response.json()["message"]


def test_private_parts_come_back() -> None:
    def cites(name: str, number: str = "", *qualifiers: Qualifier) -> Statement:
        return Statement(
            predicate=CITES,
            kind=ObjectKind.ITEM,
            object=name,
            id=number and f"urn:x:{number}",
            qualifiers=[*qualifiers],
        )

    private = PrivatePredicates([RATING, REMARK])
    page = Qualifier(predicate=PAGES, kind=ObjectKind.TEXT, object="4")
    first, second = (Qualifier(predicate=REMARK, kind=ObjectKind.TEXT, object=text) for text in ("first", "second"))
    rating = Statement(predicate=RATING, kind=ObjectKind.TEXT, object="5")
    known = [rating, cites("A"), cites("B", "1", page, first), cites("C", "2", first), cites("C", "3", second)]
    public = private.public(known)
    assert public[1] == cites("B", "1", page) and public[2:] == [cites("C"), cites("C")]
    assert private.restore([cites("A"), cites("B", "1", page), cites("C")], known) == [*known[1:], rating]
    # Somebody has removed one there, and added another one
    assert private.restore([cites("C"), cites("D")], known) == [*known[3:], cites("D"), rating]
