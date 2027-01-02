from typing import Any

import httpx2
import pytest
from bibliograph.access import Right
from bibliograph.library_api import Authorities
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

# The answers of ORCID are in `web.json`
AUTHORITIES = "/api/v1/plugins/authorities"
ORCID = "https://orcid.org/0000-0002-1825-0097"
NOBODY = "https://orcid.org/0000-0002-1694-233X"

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    return start_app()


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    return app.add_user("ann", "books", Right.EDIT)


def find(client: TestClient, text: str) -> list[Json]:
    parameters = {"source": "orcid", "kind": "person", "text": text}
    response = client.get(f"{AUTHORITIES}/libraries/books/found", params=parameters)
    assert response.status_code == 200, response.text
    found: list[Json] = response.json()
    return found


def describe(client: TestClient, pid: str) -> Json:
    response = client.get(f"{AUTHORITIES}/libraries/books/entry", params={"pid": pid, "kind": "person"})
    assert response.status_code == 200, response.text
    entry: Json = response.json()
    return entry


def test_search(app: RunningApp, ann: TestClient) -> None:
    person = {"pid": ORCID, "kind": "person", "name": "Carberry, Josiah", "note": "Brown University"}
    assert find(ann, "Carberry") == [person]
    # An iD finds its entry, also in the form of an address
    assert find(ann, "0000-0002-1825-0097") == find(ann, ORCID) == [person]
    assert find(ann, "0000-0002-1694-233X") == []
    [(_, authorities)] = app.core.services.all(Authorities)
    [fact] = authorities.facts([ORCID])[ORCID]
    assert (fact.predicate.rpartition("/")[2], fact.object) == ("affiliation", "Brown University")


def test_describe(ann: TestClient) -> None:
    entry = describe(ann, ORCID)
    assert (entry["state"], entry["name"], entry["note"]) == ("known", "Carberry, Josiah", "Brown University")
    assert describe(ann, NOBODY)["state"] == "missing"


def test_persons_whom_the_search_does_not_know_yet(app: RunningApp, ann: TestClient) -> None:
    def answer(request: httpx2.Request) -> httpx2.Response:
        if "expanded" in request.url.path:
            return httpx2.Response(200, json={"expanded-result": None, "num-found": 0})
        name = {"given-names": {"value": "New"}, "family-name": None, "credit-name": None}
        return httpx2.Response(200, json={"name": name})

    app.core.web.answer_with(answer)
    assert describe(ann, NOBODY)["name"] == "New"


def test_without_the_plugin(app: RunningApp, ann: TestClient) -> None:
    def sources() -> list[str]:
        return [source["id"] for source in ann.get(f"{AUTHORITIES}/sources").json()]

    assert sources()[0] == "orcid"
    assert app.login("admin").put("/api/v1/plugins/orcid", json={"enabled": False}).status_code == 204
    assert "orcid" not in sources() and "ror" in sources()
    assert describe(ann, ORCID)["state"] == "no_file"


def test_searches_cannot_be_changed_by_the_text(app: RunningApp, ann: TestClient) -> None:
    requests: list[httpx2.Request] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, json={})

    app.core.web.answer_with(answer)
    find(ann, 'a:* Or (b) "c')
    asked = [request for request in requests if "expanded" in request.url.path][-1]
    assert asked.url.params["q"] == " AND ".join(f"given-and-family-names:{word}" for word in ("a", "or", "b", "c"))
    parameters = {"source": "orcid", "kind": "person", "text": "*"}
    assert ann.get(f"{AUTHORITIES}/libraries/books/found", params=parameters).status_code == 400
