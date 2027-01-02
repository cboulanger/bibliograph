import time
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

REFERENCES = "/api/v1/plugins/references/libraries"
SEARCH = "/api/v1/plugins/search"
ORCID = "https://orcid.org/0000-0002-1825-0097"

Json = dict[str, Any]

BOOKS: list[Json] = [
    {
        "key": "FAUST",
        "fields": {"title": "Faust: eine Tragödie", "date": "1808", "publisher": "Cotta"},
        "creators": [{"role": "author", "family": "von Goethe", "given": "Johann Wolfgang"}],
        "tags": ["Drama", "German literature"],
    },
    {
        "key": "LETTERS",
        "fields": {"title": "Letters", "date": "March 1950", "publisher": "Straßen-Verlag"},
        "creators": [
            {"role": "editor", "family": "Goethe-Gesellschaft"},
            {"role": "author", "family": "Smith", "given": "J.", "pids": [ORCID]},
        ],
    },
    {"key": "EMPTY", "fields": {"title": "Nothing at all"}},
]


@pytest.fixture(params=["local", "remote"])
def app(request: pytest.FixtureRequest, start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", plugin_dirs=directories)
    app.core.libraries.add("books", "Books", request.param)
    app.core.access.set_library(app.core.access.add_project("books").id, "books")
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    ann = app.add_user("ann", "books", Right.EDIT)
    add(ann, "books", *BOOKS)
    return ann


def add(client: TestClient, library: str, *items: Json) -> None:
    results = client.post(f"{REFERENCES}/{library}/items", json=[{"type": "book", **item} for item in items]).json()
    assert all(result["status"] == "saved" for result in results), results


def find(client: TestClient, search: str) -> list[str]:
    response = client.get(f"{REFERENCES}/books/items", params={"search": search, "sort": "title"})
    assert response.status_code == 200, response.text
    found = response.json()
    assert found["total"] == len(found["items"])
    return [item["key"] for item in found["items"]]


def test_language(ann: TestClient) -> None:
    for search, expected in {
        "goethe": ["FAUST", "LETTERS"],
        "GOET": ["FAUST", "LETTERS"],
        "oethe": [],
        "goethe tragodie": ["FAUST"],
        '"goet"': [],
        '"wolfgang von goethe"': ["FAUST"],
        '"goethe, johann"': ["FAUST"],
        "strassen": ["LETTERS"],
        "author:goethe": ["FAUST"],
        "person:goethe": ["FAUST", "LETTERS"],
        "Title:faust": ["FAUST"],
        'title:"eine tragödie"': ["FAUST"],
        "title:goethe": [],
        "Faust: eine": ["FAUST"],
        "tag:literature": ["FAUST"],
        "year:1808": ["FAUST"],
        "year:1900-": ["LETTERS"],
        "year:-1950": ["FAUST", "LETTERS"],
        "year:1800-1900": ["FAUST"],
        "goethe -faust": ["LETTERS"],
        "goethe NOT author:goethe": ["LETTERS"],
        "NICHT goethe": ["EMPTY"],
        "faust OR nothing": ["FAUST", "EMPTY"],
        "(faust OR letters) AND year:1950": ["LETTERS"],
        "type:book cotta": ["FAUST"],
        "faust - eine": ["FAUST"],
        "": ["FAUST", "LETTERS", "EMPTY"],
        "?": ["FAUST", "LETTERS", "EMPTY"],
        'nothing "': ["EMPTY"],
        "nothing* \0": ["EMPTY"],
    }.items():
        assert sorted(find(ann, search)) == sorted(expected), search


def test_mistakes(ann: TestClient) -> None:
    for search in ("year:abc", "type:nonsense", "athor:smith", "(a", "a)", "(" * 50 + "a" + ")" * 50, "a" * 1001):
        response = ann.get(f"{REFERENCES}/books/items", params={"search": search})
        assert response.status_code in (400, 422), search


def test_index_follows_changes(ann: TestClient) -> None:
    item = ann.get(f"{REFERENCES}/books/items/LETTERS").json()
    entity = {"pid": ORCID, "kind": "person", "name": "Smith, Zoe"}
    assert find(ann, "zoe") == []
    ann.put(f"{REFERENCES}/books/entities", json=entity)
    assert find(ann, "zoe") == find(ann, "author:zoe") == find(ann, '"smith, j"') == ["LETTERS"]
    ann.delete(f"{REFERENCES}/books/entities", params={"pid": ORCID})
    assert find(ann, "zoe") == []

    change = {"key": "LETTERS", "version": item["version"], "fields": {"title": "Cards"}}
    [result] = ann.post(f"{REFERENCES}/books/items", json=[change]).json()
    assert (find(ann, "letters"), find(ann, "cards")) == ([], ["LETTERS"])
    ann.post(f"{REFERENCES}/books/deleted-items", json={"LETTERS": result["current"]["version"]})
    assert find(ann, "cards") == []


def test_old_libraries_get_an_index(app: RunningApp, ann: TestClient) -> None:
    database = app.core.libraries.open("books")
    before = ann.get(f"{REFERENCES}/books/items", params={"pids": ORCID}).json()
    assert before["total"]
    with database.write() as connection:
        connection.execute("ALTER TABLE references_creators ADD COLUMN pid TEXT")
        connection.execute("CREATE INDEX references_creators_pid ON references_creators (pid) WHERE pid IS NOT NULL")
        connection.execute("CREATE TABLE references_pids (item TEXT, field TEXT, pid TEXT)")
        connection.execute(
            "UPDATE references_creators SET pid = (SELECT pid FROM references_links WHERE references_links.item = references_creators.item AND place = ':' || position)"
        )
        connection.execute(
            "INSERT INTO references_pids SELECT item, place, pid FROM references_links WHERE place NOT LIKE ':%'"
        )
        for table in ("files", "people", "search", "texts", "links", "qualifiers", "statements"):
            connection.execute(f"DROP TABLE references_{table}")
        connection.execute("ALTER TABLE references_items DROP COLUMN trashed")
        connection.execute("ALTER TABLE references_entities DROP COLUMN own")
        connection.execute("UPDATE schema_versions SET version = 1 WHERE component = 'references'")
    database._applied = None
    assert find(ann, "faust") == ["FAUST"]
    assert ann.get(f"{REFERENCES}/books/items", params={"pids": ORCID}).json() == before


def test_all_libraries(app: RunningApp, ann: TestClient) -> None:
    for library in ("more", "secret"):
        app.core.libraries.add(library, library.title())
    project = app.core.access.add_project("More")
    app.core.access.set_library(project.id, "more")
    app.core.access.set_member(project.id, app.core.access.find_user("ann").id, Right.EDIT)
    add(ann, "more", {"key": "M", "fields": {"title": "Goethe in Weimar", "date": "1900"}}, {"fields": {"title": "x"}})

    results = ann.get(f"{SEARCH}/items", params={"search": "goethe", "sort": "year", "descending": True}).json()
    assert [(item["library"], item["key"]) for item in results["items"]] == [
        ("books", "LETTERS"),
        ("more", "M"),
        ("books", "FAUST"),
    ]
    assert {library["id"]: library["total"] for library in results["libraries"]} == {"books": 2, "more": 1}
    results = ann.get(f"{SEARCH}/items", params={"search": "goethe", "limit": 1}).json()
    assert len(results["items"]) == 1
    assert ann.get(f"{SEARCH}/items", params={"search": "year:x"}).status_code == 400

    # A library that is not available does not stop the others
    app.core.libraries.close(0)
    (app.core.settings.data_dir / "libraries" / "more.db").write_bytes(b"no database")
    app.core.libraries._open.clear()
    results = ann.get(f"{SEARCH}/items", params={"search": "goethe"}).json()
    assert [bool(library["problem"]) for library in results["libraries"]] == [False, True]
    assert len(results["items"]) == 2


def test_saved_searches(app: RunningApp, ann: TestClient) -> None:
    url = f"{SEARCH}/libraries/books/searches"
    ann.post(url, json={"name": "Old", "text": "year:-1900"})
    ann.post(url, json={"name": "Goethe", "text": "goethe"})
    ann.post(url, json={"name": "Old", "text": "year:-1850"})
    saved = ann.get(url).json()
    assert [(search["name"], search["text"]) for search in saved] == [("Goethe", "goethe"), ("Old", "year:-1850")]
    bob = app.add_user("bob", "books", Right.VIEW)
    assert len(bob.get(url).json()) == 2
    assert bob.delete(f"{url}/{saved[0]['id']}").status_code == 403
    assert ann.delete(f"{url}/{saved[0]['id']}").status_code == 204
    assert ann.delete(f"{url}/{saved[0]['id']}").status_code == 404
    assert len(ann.get(url).json()) == 1


def test_long_input_takes_no_long_time(ann: TestClient) -> None:
    start = time.monotonic()
    for text in ('"' * 1000, "-" * 1000, "a:" * 500, "NOT " * 250, "a " * 500, "( " * 500):
        ann.get(f"{REFERENCES}/books/items", params={"search": text})
    assert time.monotonic() - start < 5
