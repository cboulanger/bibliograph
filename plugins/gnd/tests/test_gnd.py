import time
from typing import Any

import httpx2
import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.library_api import Authorities
from bibliograph.testing import RunningApp, recorded_answers
from fastapi.testclient import TestClient
from sru_marc.testing import answer, field

from conftest import StartApp

# The answers of the services are in `web.json`
AUTHORITIES = "/api/v1/plugins/authorities"
SETTINGS = "/api/v1/plugins/access_admin/plugin-settings/gnd"
REFERENCES = "/api/v1/plugins/references/libraries"
ORCID = "https://orcid.org/0000-0002-1825-0097"
GND = "https://d-nb.info/gnd/118540238"

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    return start_app("gnd")


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    return app.add_user("ann", "books", Right.EDIT)


def add(client: TestClient, pid: str, family: str = "Printed") -> str:
    creator = {"role": "author", "family": family, "given": "P.", "pids": [pid]}
    item = {"type": "book", "fields": {"title": family}, "creators": [creator]}
    [result] = client.post(f"{REFERENCES}/books/items", json=[item]).json()
    assert result["status"] == "saved", result
    key: str = result["key"]
    return key


def rows(client: TestClient, **query: str) -> list[str]:
    found = client.get(f"{REFERENCES}/books/items", params=query).json()["items"]
    return [row["creators"] for row in found]


def wait_for(client: TestClient, expected: list[str], **query: str) -> None:
    for _ in range(200):
        if rows(client, **query) == expected:
            return
        time.sleep(0.05)
    assert rows(client, **query) == expected


def find(client: TestClient, source: str, kind: str, text: str) -> list[Json]:
    parameters = {"source": source, "kind": kind, "text": text}
    response = client.get(f"{AUTHORITIES}/libraries/books/found", params=parameters)
    assert response.status_code == 200, response.text
    found: list[Json] = response.json()
    return found


def describe(client: TestClient, pid: str, kind: str = "person") -> Json:
    response = client.get(f"{AUTHORITIES}/libraries/books/entry", params={"pid": pid, "kind": kind})
    assert response.status_code == 200, response.text
    entry: Json = response.json()
    return entry


def test_equivalent_identifiers(ann: TestClient) -> None:
    add(ann, ORCID)
    add(ann, GND)
    # The entry in the GND names the ORCID iD
    wait_for(ann, ["Carberry, Josiah", "Goethe, Johann Wolfgang von"])
    for pid in (ORCID, GND):
        assert len(rows(ann, pids=pid)) == 2
    assert rows(ann, pids="https://orcid.org/0000-0002-1694-233X") == []


def test_search_and_describe(ann: TestClient) -> None:
    [goethe] = find(ann, "gnd", "person", "goethe")
    assert (goethe["pid"], goethe["note"]) == (GND, "1749–1832, Schriftsteller")
    assert find(ann, "gnd", "person", "https://d-nb.info/gnd/11") == []
    # The same note as in the results of a search, and what the entry itself says about others
    assert describe(ann, GND) == {
        "pid": GND,
        "state": "known",
        "name": "Goethe, Johann Wolfgang von",
        "note": "1749–1832, Schriftsteller",
        "suggestions": [{"pid": ORCID, "label": "ORCID"}],
    }
    assert describe(ann, ORCID)["suggestions"] == [{"pid": GND, "label": "GND"}]
    # Persons are no journals
    assert describe(ann, GND, "journal")["suggestions"] == []
    assert describe(ann, "https://d-nb.info/gnd/11")["state"] == "missing"


def test_facts(app: RunningApp, ann: TestClient) -> None:
    [(_, authorities)] = app.core.services.all(Authorities)
    find(ann, "gnd", "person", "goethe")
    facts = authorities.facts([GND])[GND]
    shown = [(fact.subject, fact.predicate.replace("#", "/").rpartition("/")[2], fact.object) for fact in facts]
    writer, weimar = "https://d-nb.info/gnd/4053309-8", "https://d-nb.info/gnd/4065105-8"
    assert shown == [
        ("", "birthDate", "1749-08-28"),
        ("", "deathDate", "1832-03-22"),
        ("", "hasOccupation", writer),
        (writer, "label", "Schriftsteller"),
        ("", "workLocation", weimar),
        (weimar, "label", "Weimar"),
    ]


def entry(number: str, name: str, *fields: str, letter: str = "p", heading: str = "100") -> str:
    """An entry of the GND. Without a name, it was merged into another one."""
    named = field(heading, _a=name) if name else ""
    return "".join([field("035", _a=f"(DE-588){number}"), field("075", _b=letter), named, *fields])


def test_known_people_come_first_in_the_gnd(app: RunningApp, ann: TestClient) -> None:
    queries: list[str] = []
    details = [field("670", _a="Book")] * 5

    def search(request: httpx2.Request) -> httpx2.Response:
        queries.append(request.url.params["query"])
        if queries[-1].endswith("COD=s"):
            known = entry("118594893", "Plato", field("400", _a="Platon"), *details)
            return httpx2.Response(200, text=answer(known, entry("22", "Mu\u0308ller, Platon", field("550", _a="x"))))
        relative = entry("11", "Aristoteles", field("500", _a="Platon"), *details, *details)
        return httpx2.Response(
            200, text=answer(relative, entry("22", "Mu\u0308ller, Platon"), entry("33", ""), total=300)
        )

    app.core.web.answer_with(search)
    names = [found["name"] for found in find(ann, "gnd", "person", "platon")]
    assert names == ["Plato", "Müller, Platon", "Aristoteles"]
    # Words of the query language are only words
    find(ann, "gnd", "person", 'a" or BBG=* Mu\u0308ller')
    assert queries[-2] == 'PER="a" and PER="or" and PER="bbg" and PER="müller" and BBG=Tp*'


def test_entries_of_the_gnd(app: RunningApp, ann: TestClient) -> None:
    entries = [
        entry("12", ""),
        entry("13", "Ludwig", field("035", _z="(DE-588)12"), field("548", _a="XX.09.1638-1715", _4="datl")),
        entry("14", "Universität", field("551", _a="Bonn", _4="orta"), letter="b", heading="110"),
        entry("15", "Bonn", field("024", _a="2946447", _2="geonames"), letter="g", heading="151"),
        entry("16", "Old", field("548", _a="ca. 1700-", _4="datl")),
        entry("17", "Sociology", letter="s", heading="150"),
    ]
    app.core.web.answer_with(lambda request: httpx2.Response(200, text=answer(*entries)))
    shown = {}
    for number in ("12", "13", "14", "15", "16", "17", "18"):
        found = describe(ann, f"https://d-nb.info/gnd/{number}")
        shown[number] = (found["state"], found.get("name"), found.get("note"))
    assert shown["12"] == shown["13"] == ("known", "Ludwig", "1638–1715")
    assert shown["14"] == ("known", "Universität", "Bonn")
    assert shown["15"] == ("known", "Bonn", "")
    assert shown["16"] == ("known", "Old", "")
    assert shown["17"][0] == shown["18"][0] == "missing"


@pytest.mark.parametrize("text", ["<searchRetrieveResponse/>", "Access denied", ""])
def test_the_gnd_answers_something_else(app: RunningApp, ann: TestClient, text: str) -> None:
    app.core.web.answer_with(lambda request: httpx2.Response(200, text=text))
    parameters = {"source": "gnd", "kind": "person", "text": "x"}
    assert ann.get(f"{AUTHORITIES}/libraries/books/found", params=parameters).status_code == 502


def test_the_service_for_the_gnd_can_be_chosen(app: RunningApp, ann: TestClient) -> None:
    [(_, authorities)] = app.core.services.all(Authorities)
    admin = app.login("admin")
    answers = recorded_answers((ROOT / "plugins",))
    asked: set[str] = set()

    def answer(request: httpx2.Request) -> httpx2.Response:
        asked.add(request.url.host)
        return httpx2.Response(403) if request.url.host == "services.dnb.de" else answers(request)

    app.core.web.answer_with(answer)
    add(ann, GND)
    for _ in range(200):
        if asked:
            break
        time.sleep(0.05)
    assert admin.post(f"{SETTINGS}/check").status_code == 502
    assert asked == {"services.dnb.de"}
    asked.clear()

    assert admin.put(SETTINGS, json={"service": "lobid"}).is_success
    assert "Goethe" in admin.post(f"{SETTINGS}/check").json()["message"]
    # The same record as from the other service
    [goethe] = find(ann, "gnd", "person", "goethe")
    assert (goethe["name"], goethe["note"]) == ("Goethe, Johann Wolfgang von", "1749–1832, Schriftsteller")
    lobid = authorities.facts([GND])
    assert describe(ann, GND)["suggestions"] == [{"pid": ORCID, "label": "ORCID"}]
    assert asked == {"lobid.org"}
    assert [source["id"] for source in ann.get(f"{AUTHORITIES}/sources").json()].count("gnd") == 1

    app.core.web.answer_with(answers)
    assert admin.put(SETTINGS, json={"service": None}).is_success
    find(ann, "gnd", "person", "goethe")
    assert lobid and authorities.facts([GND]) == lobid
