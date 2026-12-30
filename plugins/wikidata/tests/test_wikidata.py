import sqlite3
import time
from typing import Any

import httpx2
import pytest
from bibliograph.access import Right
from bibliograph.library_api import Authorities
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

AUTHORITIES = "/api/v1/plugins/authorities"
SETTINGS = "/api/v1/plugins/access_admin/plugin-settings/wikidata"
ITEMS = "/api/v1/plugins/references/libraries/books/items"
ENTITY = "http://www.wikidata.org/entity/"

Json = dict[str, Any]


def statement(value: object, rank: str = "normal") -> Json:
    return {"rank": rank, "mainsnak": {"snaktype": "value", "datavalue": {"value": value}}}


def item(number: str) -> Json:
    return statement({"entity-type": "item", "id": number})


def date(text: str, precision: int = 11, rank: str = "normal", calendar: str = "Q1985786") -> Json:
    return statement({"time": text, "precision": precision, "calendarmodel": ENTITY + calendar}, rank)


def texts(**values: str) -> Json:
    return {language: {"language": language, "value": value} for language, value in values.items()}


UNKNOWN: Json = {"rank": "normal", "mainsnak": {"snaktype": "somevalue"}}
PERSON = [item("Q5")]
PLACE = [statement({"latitude": 48.1, "longitude": 11.5, "precision": 0.0001})]
ENTITIES: Json = {
    "Q1": {
        "labels": texts(en="Johann Wolfgang von Goethe", de="Johann Wolfgang von Goethe"),
        "descriptions": texts(en="German writer (1749–1832)", de="deutscher Dichter"),
        "claims": {
            "P31": PERSON,
            "P734": [item("Q101"), item("Q102")],
            "P569": [
                date("+1700-00-00T00:00:00Z", 9, "deprecated"),
                date("+1749-08-28T00:00:00Z", rank="preferred", calendar="Q1985727"),
            ],
            "P570": [date("+1832-03-22T00:00:00Z")],
            "P227": [statement("118540238")],
            "P496": [UNKNOWN],
        },
    },
    "Q2": {
        "labels": texts(mul="Gabriel García Márquez"),
        "claims": {
            "P31": PERSON,
            "P734": [item("Q103")],
            "P1950": [item("Q104")],
            "P569": [date("+1927-03-06T00:00:00Z")],
        },
    },
    "Q3": {
        "labels": texts(en="Mao Zedong"),
        "claims": {"P31": PERSON, "P734": [item("Q105")], "P569": [date("+1800-00-00T00:00:00Z", 7)]},
    },
    "Q4": {"labels": texts(fr="Platon"), "claims": {"P31": PERSON, "P569": [date("-0427-00-00T00:00:00Z", 9)]}},
    "Q6": {
        "labels": texts(en="Munich", de="München"),
        "descriptions": texts(en="capital of Bavaria", de="Hauptstadt Bayerns"),
        "claims": {"P625": PLACE, "P1566": [statement("2867714")], "P1454": [UNKNOWN], "P1082": [UNKNOWN]},
    },
    "Q7": {
        "labels": texts(en="Brown University"),
        "claims": {"P625": PLACE, "P6782": [statement("05gq02987")], "P31": [UNKNOWN]},
    },
    "Q8": {
        "labels": texts(en="Journal of Findings"),
        "descriptions": texts(en="scientific journal"),
        "claims": {"P236": [statement("0378-5955"), statement("0028-0836", "deprecated"), statement("wrong")]},
    },
    "Q9": {"labels": texts(en="Findings Press"), "claims": {"P31": [item("Q2085381")]}},
    "Q12": {
        "labels": texts(en="Creative Commons Attribution 4.0 International"),
        "descriptions": texts(en="Creative Commons license"),
        "claims": {"P31": [item("Q284742")], "P2479": [statement("CC-BY-4.0")]},
    },
    "Q13": {"labels": texts(en="public domain"), "claims": {"P31": [item("Q50424085")]}},
    "Q14": {
        "labels": texts(en="German", de="Deutsch"),
        "descriptions": texts(en="West Germanic language"),
        "claims": {"P218": [statement("de")], "P219": [statement("deu"), statement("ger")], "P220": [statement("deu")]},
    },
    "Q15": {
        "labels": texts(en="K10plus"),
        "descriptions": texts(en="library union catalog"),
        "claims": {"P31": [item("Q526334")]},
    },
    "Q10": {"descriptions": texts(en="has no name"), "claims": {"P31": PERSON}},
    "Q101": {"labels": texts(en="Goethe")},
    "Q102": {"labels": texts(de="von Goethe")},
    "Q103": {"labels": texts(mul="García")},
    "Q104": {"labels": texts(mul="Márquez")},
    "Q105": {"labels": texts(en="Mao")},
}


class Service:
    """Answers like Wikidata, with the items above."""

    def __init__(self) -> None:
        self.found: list[str] = []
        """What each search finds"""
        self.requests: list[Json] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.host != "www.wikidata.org":
            return httpx2.Response(404)
        parameters = dict(request.url.params)
        self.requests.append(parameters)
        if parameters["action"] == "query":
            return httpx2.Response(200, json={"query": {"search": [{"title": number} for number in self.found]}})
        entities: Json = {}
        for number in parameters["ids"].split("|"):
            if number == "Q999":
                return httpx2.Response(200, json={"error": {"code": "no-such-entity"}})
            if number == "Q11":  # merged with Q6
                entities["Q6"] = {"id": "Q6", **ENTITIES["Q6"]}
            else:
                entities[number] = {"id": number, **ENTITIES.get(number, {"missing": ""})}
        return httpx2.Response(200, json={"entities": entities})


@pytest.fixture
def service() -> Service:
    return Service()


@pytest.fixture
def app(start_app: StartApp, service: Service) -> RunningApp:
    app = start_app()
    app.core.web.answer_with(service)
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    return app.add_user("ann", "books", Right.EDIT)


def find(client: TestClient, kind: str, text: str) -> list[Json]:
    parameters = {"source": "wikidata", "kind": kind, "text": text}
    response = client.get(f"{AUTHORITIES}/libraries/books/found", params=parameters)
    assert response.status_code == 200, response.text
    found: list[Json] = response.json()
    return found


def shown(client: TestClient, expected: str, **query: str) -> None:
    """Wait until the table shows these creators in its only row."""
    rows: list[str] = []
    for _ in range(200):
        rows = [row["creators"] for row in client.get(ITEMS, params=query).json()["items"]]
        if rows == [expected]:
            return
        time.sleep(0.05)
    assert rows == [expected]


def add(client: TestClient, number: str) -> None:
    creator = {"role": "author", "family": "Printed", "pids": [ENTITY + number]}
    [result] = client.post(ITEMS, json=[{"type": "book", "creators": [creator]}]).json()
    assert result["status"] == "saved", result


def test_search_for_persons(ann: TestClient, service: Service) -> None:
    service.found = ["Q1", "Q2", "Q3", "Q4", "Q10"]
    found = find(ann, "person", 'Goethe, J. "W." haswbstatement:P31=Q6 OR von')
    assert [(entry["name"], entry["note"]) for entry in found] == [
        ("Goethe, Johann Wolfgang von", "German writer (1749–1832)"),
        ("García Márquez, Gabriel", "* 1927"),
        ("Mao Zedong", ""),
        ("Platon", ""),
    ]
    assert (found[0]["pid"], found[0]["kind"]) == (f"{ENTITY}Q1", "person")
    # Neither initials nor characters with a meaning are sent
    assert service.requests[0]["srsearch"] == " ".join(
        [
            "haswbstatement:P31=Q5",
            *(f"inlabel:{word}" for word in ("goethe", "haswbstatement", "p31", "q6", "or", "von")),
        ]
    )
    assert len(service.requests) == 3


@pytest.mark.parametrize(
    ("kind", "number", "name", "note"),
    [
        ("place", "Q6", "Munich", "capital of Bavaria"),
        ("organization", "Q7", "Brown University", ""),
        ("journal", "Q8", "Journal of Findings", "0378-5955 wrong, scientific journal"),
        ("publisher", "Q9", "Findings Press", ""),
        (
            "license",
            "Q12",
            "Creative Commons Attribution 4.0 International",
            "CC-BY-4.0, Creative Commons license",
        ),
        ("license", "Q13", "public domain", ""),
        ("language", "Q14", "German", "de deu ger, West Germanic language"),
        ("catalog", "Q15", "K10plus", "library union catalog"),
    ],
)
def test_other_kinds(ann: TestClient, service: Service, kind: str, number: str, name: str, note: str) -> None:
    service.found = [number]
    entry = {"pid": ENTITY + number, "kind": kind, "name": name, "note": note}
    assert find(ann, kind, "x") == [entry]
    # The same comes for the number or the address of the item, which needs no search
    service.requests.clear()
    assert find(ann, kind, number) == find(ann, kind, f"https://www.wikidata.org/wiki/{number}") == [entry]
    assert {request["action"] for request in service.requests} == {"wbgetentities"}


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("CC BY 4.0", "cc by 4 0"),
        ("https://creativecommons.org/licenses/by-nc/4.0/legalcode.de", "cc by nc 4 0"),
        ("http://creativecommons.org/publicdomain/zero/1.0/", "cc zero 1 0"),
        ("https://creativecommons.org/", "https creativecommons org"),
    ],
)
def test_search_for_licenses(ann: TestClient, service: Service, text: str, words: str) -> None:
    find(ann, "license", text)
    condition, *labels = service.requests[0]["srsearch"].split()
    assert condition.startswith("haswbstatement:P2479|P31=Q79719|")
    assert labels == [f"inlabel:{word}" for word in words.split()]


@pytest.mark.parametrize(
    ("text", "codes"), [("de", ["de"]), ("de-CH", ["de"]), ("ger eng", ["ger", "eng"]), ("Deutsch", [])]
)
def test_search_for_languages(ann: TestClient, service: Service, text: str, codes: list[str]) -> None:
    service.found = ["Q14"]
    assert [entry["name"] for entry in find(ann, "language", text)] == ["German"]
    if codes:
        conditions = [f"{name}={code}" for code in codes for name in ("P218", "P219", "P220")]
        assert service.requests[0]["srsearch"] == f"haswbstatement:{'|'.join(conditions)}"
    else:
        assert service.requests[0]["srsearch"] == "haswbstatement:P218|P219|P220|P31=Q34770 inlabel:deutsch"


def test_languages_with_names_like_codes(ann: TestClient, service: Service) -> None:
    assert find(ann, "language", "Yue") == []
    assert [request["srsearch"].rpartition(" ")[2] for request in service.requests] == [
        "haswbstatement:P218=yue|P219=yue|P220=yue",
        "inlabel:yue",
    ]


@pytest.mark.parametrize(
    ("text", "words"),
    [("DOI.org (Crossref)", "crossref"), ("K10plus ISBN", "k10plus"), ("DOI.org", "doi org")],
)
def test_search_for_catalogs(ann: TestClient, service: Service, text: str, words: str) -> None:
    find(ann, "catalog", text)
    condition, *labels = service.requests[0]["srsearch"].split()
    assert condition.startswith("haswbstatement:P791|P31=Q526334|")
    assert labels == [f"inlabel:{word}" for word in words.split()]


def test_nothing_is_found(ann: TestClient) -> None:
    for text in ("nobody", "Q404", "Q999", "Q10"):
        assert find(ann, "person", text) == []


def test_language(app: RunningApp, ann: TestClient, service: Service) -> None:
    app.login("admin").put(SETTINGS, json={"language": "de"}).raise_for_status()
    service.found = ["Q6", "Q7"]
    assert [entry["name"] for entry in find(ann, "place", "x")] == ["München", "Brown University"]


def test_names_and_equivalents_of_linked_items(ann: TestClient) -> None:
    add(ann, "Q1")
    shown(ann, "Goethe, Johann Wolfgang von")
    # The item in Wikidata names the entry in the GND
    shown(ann, "Goethe, Johann Wolfgang von", pids="https://d-nb.info/gnd/118540238")


def test_dates_of_life(app: RunningApp, ann: TestClient) -> None:
    [(_, authorities)] = app.core.services.all(Authorities)
    dates = {}
    for number in ("Q1", "Q2", "Q3", "Q4"):
        find(ann, "person", number)
        facts = authorities.facts([ENTITY + number]).get(ENTITY + number, [])
        dates[number] = [(fact.predicate.rpartition("/")[2], fact.object) for fact in facts]
    # In the old calendar, only the year is certain
    assert dates == {
        "Q1": [("birthDate", "1749-08-28"), ("deathDate", "1832")],
        "Q2": [("birthDate", "1927")],
        "Q3": [],
        "Q4": [],
    }


def test_items_that_were_merged(ann: TestClient) -> None:
    add(ann, "Q11")
    shown(ann, "Munich")
    shown(ann, "Munich", pids=f"{ENTITY}Q6")
    shown(ann, "Munich", pids="https://sws.geonames.org/2867714/")


def test_names_come_when_the_plugin_is_switched_on(app: RunningApp, ann: TestClient, service: Service) -> None:
    admin = app.login("admin")
    admin.put("/api/v1/plugins/wikidata", json={"enabled": False}).raise_for_status()
    assert "wikidata" not in [source["id"] for source in ann.get(f"{AUTHORITIES}/sources").json()]
    add(ann, "Q1")
    app.settle()
    shown(ann, "Printed")
    assert not service.requests
    admin.put("/api/v1/plugins/wikidata", json={"enabled": True}).raise_for_status()
    shown(ann, "Goethe, Johann Wolfgang von")


def test_wanted_names_wait_while_the_plugin_is_off(app: RunningApp, ann: TestClient, service: Service) -> None:
    admin = app.login("admin")
    app.core.web.answer_with(lambda request: httpx2.Response(403))
    add(ann, "Q1")
    time.sleep(0.2)
    records = app.core.settings.data_dir / "plugins" / "authorities" / "authorities.db"
    assert records.exists()
    admin.put("/api/v1/plugins/wikidata", json={"enabled": False}).raise_for_status()
    app.core.web.answer_with(service)
    # The next start of `authorities` finds the item that is due, but nobody who could be asked for it
    with sqlite3.connect(records) as connection:
        connection.execute("UPDATE records SET due = 0")
    for enabled in (False, True):
        admin.put("/api/v1/plugins/authorities", json={"enabled": enabled}).raise_for_status()
    time.sleep(0.3)
    admin.put("/api/v1/plugins/wikidata", json={"enabled": True}).raise_for_status()
    shown(ann, "Goethe, Johann Wolfgang von")


def test_errors_with_the_status_200(app: RunningApp, ann: TestClient) -> None:
    app.core.web.answer_with(lambda request: httpx2.Response(200, json={"error": {"code": "maxlag"}}))
    parameters = {"source": "wikidata", "kind": "person", "text": "x"}
    response = ann.get(f"{AUTHORITIES}/libraries/books/found", params=parameters)
    assert (response.status_code, "maxlag" in response.text) == (502, True)
