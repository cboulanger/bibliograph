import time
from collections.abc import Sequence
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.citation_api import (
    Citation,
    CitationSource,
    CitationSources,
    Direction,
    FoundCitations,
    Work,
    work_address,
)
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

PLUGIN = "/api/v1/plugins/citation_data"
REFERENCES = "/api/v1/plugins/references/libraries"
CITES = "http://purl.org/spar/cito/cites"
EVIDENCE = "https://example.org/evidence"

Json = dict[str, Any]


class Service(CitationSource, CitationSources):
    """Knows some citations, by the first identifiers of both publications."""

    id = "test"
    label = "Test service"
    batch_size = 2

    def __init__(self) -> None:
        self.pairs: list[tuple[str, str]] = []
        self.asked: list[list[list[str]]] = []

    def citation_sources(self) -> Sequence[CitationSource]:
        return (self,)

    def find(self, works: Sequence[Sequence[str]]) -> FoundCitations:
        self.asked.append([list(ids) for ids in works])
        citations = []
        for place, ids in enumerate(works):
            for citing, cited in self.pairs:
                if citing in ids:
                    other = Work(ids=[cited])
                    citations.append(Citation(asked=place, direction=Direction.CITES, other=other, source=EVIDENCE))
                if cited in ids:
                    other = Work(ids=[citing])
                    citations.append(Citation(asked=place, direction=Direction.CITED_BY, other=other, source=EVIDENCE))
        return FoundCitations(citations=citations, problems=["Something is missing"])

    def describe(self, works: Sequence[Work]) -> list[Work]:
        return [work.model_copy(update={"title": f"Title of {work.ids[0]}", "year": "1999"}) for work in works]


@pytest.fixture
def service() -> Service:
    return Service()


@pytest.fixture
def app(start_app: StartApp, service: Service) -> RunningApp:
    app = start_app("simulated_remote", plugin_dirs=(ROOT / "plugins", ROOT / "tests" / "plugins"))
    app.core.services.add(CitationSources, "test", service)
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    return app.add_user("ann", "books", Right.EDIT)


def add(client: TestClient, *items: Json) -> None:
    results = client.post(f"{REFERENCES}/books/items", json=list(items)).json()
    assert [result["status"] for result in results] == ["saved"] * len(items)


def article(key: str, doi: str = "", **fields: str) -> Json:
    creators = [{"role": "author", "family": key.title(), "given": "A."}]
    named = {"title": f"About {key}", "date": "May 2001", **({"DOI": doi} if doi else {}), **fields}
    return {"key": key, "type": "journalArticle", "fields": named, "creators": creators}


def find(app: RunningApp, client: TestClient, *items: str) -> Json:
    response = client.post(f"{PLUGIN}/libraries/books/searches", json={"source": "test", "items": items})
    assert response.status_code == 200, response.text
    for _ in range(500):
        job = app.core.jobs.manager.store.get(response.json()["job"])
        assert job is not None
        if job.finished:
            assert isinstance(job.result, dict), job.error
            return job.result
        time.sleep(0.01)
    raise AssertionError("The job does not end")


def statements(client: TestClient, key: str) -> list[Json]:
    found: list[Json] = client.get(f"{REFERENCES}/books/items/{key}").json()["statements"]
    return found


def store(client: TestClient, links: list[Json]) -> Json:
    response = client.post(f"{PLUGIN}/libraries/books/relations", json={"links": links})
    assert response.status_code == 200, response.text
    result: Json = response.json()
    return result


def pairs(found: Json) -> list[tuple[str, str]]:
    return [(link["citing"]["key"], link["cited"]["key"]) for link in found["links"]]


def test_citations_between_items(app: RunningApp, ann: TestClient, service: Service) -> None:
    add(
        ann,
        article("a", "https://doi.org/10.1/A"),
        article("b", url="https://doi.org/10.1/b"),
        article("c", extra="Something: else\nPMID: 007"),
        article("d"),
    )
    service.pairs = [
        ("doi:10.1/a", "doi:10.1/b"),
        ("pmid:7", "doi:10.1/a"),
        ("doi:10.1/a", "doi:10.1/a"),
        ("doi:10.1/a", "doi:10.9/elsewhere"),
        ("doi:10.9/later", "doi:10.1/b"),
    ]
    found = find(app, ann, "a", "b", "c", "d")
    assert service.asked == [[["doi:10.1/a"], ["doi:10.1/b"]], [["pmid:7"]]]
    # Each one once, although both ends were asked for
    assert pairs(found) == [("a", "b"), ("c", "a")]
    assert found["links"][0]["citing"]["label"] == "A (2001): About a"
    numbers = {name: found[name] for name in ("present", "unknown", "cited_elsewhere", "citing_elsewhere")}
    assert numbers == {"present": 0, "unknown": 1, "cited_elsewhere": 1, "citing_elsewhere": 1}
    assert found["problems"] == ["Something is missing"]
    # Nothing is stored before the user has decided
    assert statements(ann, "a") == []

    assert store(ann, found["links"]) == {"added": 2, "problems": []}
    [statement] = statements(ann, "a")
    assert (statement["predicate"], statement["kind"], statement["object"]) == (CITES, "item", "b")
    [source] = statement["qualifiers"]
    assert (source["kind"], source["object"]) == ("iri", EVIDENCE)

    again = find(app, ann, "a", "b", "c")
    assert (again["links"], again["present"]) == ([], 2)
    # Somebody else can have added them in the meantime
    assert store(ann, found["links"])["added"] == 0
    assert len(statements(ann, "a")) == 1


def test_publications_elsewhere(app: RunningApp, ann: TestClient, service: Service) -> None:
    add(ann, article("a", "10.1/a"))
    service.pairs = [("doi:10.1/a", "doi:10.9/x<1>"), ("doi:10.1/a", "wikidata:Q7")]
    found = find(app, ann, "a")
    assert [link["cited"]["label"] for link in found["links"]] == [
        "(1999): Title of doi:10.9/x<1>",
        "(1999): Title of wikidata:Q7",
    ]
    assert store(ann, found["links"][:1])["added"] == 1
    [statement] = statements(ann, "a")
    assert (statement["kind"], statement["object"]) == ("iri", "https://doi.org/10.9/x%3C1%3E")
    found = find(app, ann, "a")
    assert (len(found["links"]), found["present"]) == (1, 1)

    # When the publication comes into the library, the relation leads to its item
    add(ann, article("x", "10.9/x<1>"))
    found = find(app, ann, "a")
    assert pairs(found) == [("a", "x"), ("a", "")]
    store(ann, found["links"][:1])
    [moved] = statements(ann, "a")
    assert (moved["kind"], moved["object"]) == ("item", "x")
    assert (moved["id"], moved["qualifiers"]) == (statement["id"], statement["qualifiers"])


def test_other_relations_are_kept(app: RunningApp, ann: TestClient, service: Service) -> None:
    critique = {"predicate": "http://purl.org/spar/cito/critiques", "kind": "item", "object": "b"}
    cited = {"predicate": "http://purl.org/spar/cito/isCitedBy", "kind": "item", "object": "c"}
    add(
        ann, article("b", "10.1/b"), article("c", "10.1/c"), {**article("a", "10.1/a"), "statements": [critique, cited]}
    )
    service.pairs = [("doi:10.1/a", "doi:10.1/b"), ("doi:10.1/a", "doi:10.1/c")]
    found = find(app, ann, "a")
    # A critique is a citation too
    assert (pairs(found), found["present"]) == ([("a", "c")], 1)
    store(ann, found["links"])
    assert [each["object"] for each in statements(ann, "a")] == ["b", "c", "c"]


def test_the_isbn_of_a_chapter_is_that_of_the_book(app: RunningApp, ann: TestClient, service: Service) -> None:
    add(
        ann,
        {"key": "chapter", "type": "bookSection", "fields": {"title": "Chapter", "ISBN": "978-3-16-148410-0"}},
        {"key": "book", "type": "book", "fields": {"title": "Book", "ISBN": "3-16-148410-X 0-306-40615-2"}},
        article("a", "10.1/a"),
    )
    service.pairs = [("doi:10.1/a", "isbn:9783161484100")]
    assert pairs(find(app, ann, "a")) == [("a", "book")]


def test_deleted_items(app: RunningApp, ann: TestClient, service: Service) -> None:
    add(ann, article("a", "10.1/a"), article("b", "10.1/b"))
    service.pairs = [("doi:10.1/a", "doi:10.1/b")]
    found = find(app, ann, "b")
    version = ann.get(f"{REFERENCES}/books/items/a").json()["version"]
    ann.post(f"{REFERENCES}/books/deleted-items", json={"a": version})
    assert store(ann, found["links"]) == {
        "added": 0,
        "problems": ["A (2001): About a: the item does not exist any more"],
    }


def test_a_library_of_another_system(app: RunningApp, ann: TestClient) -> None:
    """The simulated system has no fields for identifiers, so only adding relations can be tried."""
    app.core.libraries.add("remote", "remote", "remote")
    app.core.access.set_library(app.core.access.find_project("books").id, "remote")
    items = [{"key": key, "type": "book", "fields": {"title": key}} for key in ("a", "b")]
    results = ann.post(f"{REFERENCES}/remote/items", json=items).json()
    assert [result["status"] for result in results] == ["saved"] * 2
    link = {"citing": {"key": "a", "label": "a"}, "cited": {"key": "b", "label": "b"}, "source": EVIDENCE}
    response = ann.post(f"{PLUGIN}/libraries/remote/relations", json={"links": [link]})
    assert response.json() == {"added": 1, "problems": []}
    assert ann.get(f"{REFERENCES}/remote/items/a").json()["statements"][0]["object"] == "b"


def test_rights_and_mistakes(app: RunningApp, ann: TestClient) -> None:
    add(ann, article("a", "10.1/a"))
    bob = app.add_user("bob", "books", Right.VIEW)
    search = {"source": "test", "items": ["a"]}
    assert bob.post(f"{PLUGIN}/libraries/books/searches", json=search).status_code == 403
    link = {"citing": {"key": "a", "label": "A"}, "cited": {"key": "b", "label": "B"}, "source": EVIDENCE}
    assert bob.post(f"{PLUGIN}/libraries/books/relations", json={"links": [link]}).status_code == 403
    ann = app.login("ann")
    assert ann.post(f"{PLUGIN}/libraries/books/searches", json={**search, "source": "x"}).status_code == 400
    link["cited"] = {"label": "Without an address"}
    assert ann.post(f"{PLUGIN}/libraries/books/relations", json={"links": [link]}).status_code == 400
    assert {"id": "test", "label": "Test service"} in ann.get(f"{PLUGIN}/sources").json()


def test_addresses() -> None:
    assert work_address("pmid:7") == "https://pubmed.ncbi.nlm.nih.gov/7/"
    assert work_address("wikidata:Q7") == "http://www.wikidata.org/entity/Q7"
    assert work_address("openalex:W7") == "https://openalex.org/W7"
    assert work_address("isbn:9783161484100") == ""
