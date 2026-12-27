import time
from pathlib import Path
from typing import Any

import httpx2
import pytest
from bibliograph.access import Right
from bibliograph.authority_facts import BORN, date_fact
from bibliograph.config import ROOT
from bibliograph.library_api import Authorities
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

# The answers of the services are in `web.json`
PLUGIN = "/api/v1/plugins/authorities"
REFERENCES = "/api/v1/plugins/references/libraries"
ORCID = "https://orcid.org/0000-0002-1825-0097"
GND = "https://d-nb.info/gnd/118540238"
DIRECTORIES: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    app = start_app("simulated_remote", plugin_dirs=DIRECTORIES)
    project = app.core.access.add_project("books")
    for library in ("local", "remote"):
        app.core.libraries.add(library, library, library)
        app.core.access.set_library(project.id, library)
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    user = app.core.access.add_user("ann", "correct horse")
    app.core.access.set_member(app.core.access.find_project("books").id, user.id, Right.EDIT)
    return app.login("ann")


def add(client: TestClient, library: str, pid: str, family: str = "Printed") -> str:
    creator = {"role": "author", "family": family, "given": "P.", "pids": [pid]}
    item = {"type": "book", "fields": {"title": family}, "creators": [creator]}
    [result] = client.post(f"{REFERENCES}/{library}/items", json=[item]).json()
    assert result["status"] == "saved", result
    key: str = result["key"]
    return key


def rows(client: TestClient, library: str, **query: str) -> list[str]:
    found = client.get(f"{REFERENCES}/{library}/items", params=query).json()["items"]
    return [row["creators"] for row in found]


def wait_for(client: TestClient, library: str, expected: list[str], **query: str) -> None:
    for _ in range(200):
        if rows(client, library, **query) == expected:
            return
        time.sleep(0.05)
    assert rows(client, library, **query) == expected


@pytest.mark.parametrize("library", ["local", "remote"])
def test_names_replace_identifiers(ann: TestClient, library: str) -> None:
    key = add(ann, library, ORCID)
    wait_for(ann, library, ["Carberry, Josiah"])
    # They are found by the name and by the printed name, and citations need the latter
    assert rows(ann, library, search="carberry") == ["Carberry, Josiah"]
    assert rows(ann, library, search="printed") == ["Carberry, Josiah"]
    creator = ann.get(f"{REFERENCES}/{library}/items/{key}").json()["creators"][0]
    assert (creator["family"], creator["name"]) == ("Printed", "Carberry, Josiah")
    # The next item has the name at once
    add(ann, library, ORCID, "Another")
    assert rows(ann, library) == ["Carberry, Josiah"] * 2


def test_names_come_after_the_plugin_is_switched_on(app: RunningApp, ann: TestClient) -> None:
    admin = app.login("admin")
    assert admin.put("/api/v1/plugins/authorities", json={"enabled": False}).status_code == 204
    add(ann, "local", ORCID)
    assert rows(ann, "local") == ["Printed, P."]
    assert admin.put("/api/v1/plugins/authorities", json={"enabled": True}).status_code == 204
    wait_for(ann, "local", ["Carberry, Josiah"])


def test_equivalent_identifiers(ann: TestClient) -> None:
    add(ann, "local", ORCID)
    add(ann, "local", GND)
    # The entry in the GND names the ORCID iD
    wait_for(ann, "local", ["Carberry, Josiah", "Goethe, Johann Wolfgang von"])
    for pid in (ORCID, GND):
        assert len(rows(ann, "local", pids=pid)) == 2
    assert rows(ann, "local", pids="https://orcid.org/0000-0002-1694-233X") == []


def test_own_names_come_first(ann: TestClient) -> None:
    add(ann, "local", ORCID)
    wait_for(ann, "local", ["Carberry, Josiah"])
    assert ann.get(f"{REFERENCES}/local/entities").json() == []
    name = {"pid": ORCID, "kind": "person", "name": "Our Josiah"}
    assert ann.put(f"{PLUGIN}/libraries/local/names", json=name).status_code == 204
    assert rows(ann, "local") == ["Our Josiah"]
    assert ann.put(f"{PLUGIN}/libraries/local/names", json={**name, "name": ""}).status_code == 204
    assert rows(ann, "local") == ["Carberry, Josiah"]

    entity = ann.post(f"{PLUGIN}/libraries/local/entities", json={"kind": "person", "name": "Smith, Jane"}).json()
    assert entity["pid"].startswith("urn:uuid:")
    assert find(ann, "library", "person", "jané") == [entity]
    name = {"pid": entity["pid"], "kind": "person", "name": ""}
    assert ann.put(f"{PLUGIN}/libraries/local/names", json=name).status_code == 400
    assert ann.put(f"{PLUGIN}/libraries/local/names", json={**name, "pid": "x"}).status_code == 422


def find(client: TestClient, source: str, kind: str, text: str) -> list[Json]:
    parameters = {"source": source, "kind": kind, "text": text}
    response = client.get(f"{PLUGIN}/libraries/local/found", params=parameters)
    assert response.status_code == 200, response.text
    found: list[Json] = response.json()
    return found


def describe(client: TestClient, pid: str, kind: str = "person") -> Json:
    response = client.get(f"{PLUGIN}/libraries/local/entry", params={"pid": pid, "kind": kind})
    assert response.status_code == 200, response.text
    entry: Json = response.json()
    return entry


def test_describe_linked_entries(app: RunningApp, ann: TestClient) -> None:
    # The same note as in the results of a search, and what the entry itself says about others
    assert describe(ann, GND) == {
        "pid": GND,
        "state": "known",
        "name": "Goethe, Johann Wolfgang von",
        "note": "1749–1832, Schriftsteller",
        "suggestions": [{"pid": ORCID, "label": "ORCID"}],
    }
    carberry = describe(ann, ORCID)
    assert (carberry["name"], carberry["note"]) == ("Carberry, Josiah", "Brown University")
    assert carberry["suggestions"] == [{"pid": GND, "label": "GND"}]
    # Persons are no places
    assert describe(ann, GND, "journal")["suggestions"] == []

    name = {"pid": ORCID, "kind": "person", "name": "Our Josiah"}
    ann.put(f"{PLUGIN}/libraries/local/names", json=name)
    carberry = describe(ann, ORCID)
    assert (carberry["name"], carberry["note"]) == ("Our Josiah", "Brown University")

    own = ann.post(f"{PLUGIN}/libraries/local/entities", json={"kind": "person", "name": "Smith", "note": "x"}).json()
    entry = describe(ann, own["pid"])
    assert (entry["state"], entry["name"], entry["note"]) == ("known", "Smith", "x")

    assert describe(ann, "https://d-nb.info/gnd/11")["state"] == "missing"
    assert describe(ann, "https://example.org/1")["state"] == "no_file"
    app.core.web.answer_with(lambda request: httpx2.Response(403))
    assert describe(ann, "https://orcid.org/0000-0002-1694-233X")["state"] == "failed"
    assert describe(ann, GND)["state"] == "known"


def test_search(ann: TestClient) -> None:
    [person] = find(ann, "orcid", "person", "Carberry")
    assert person == {"pid": ORCID, "kind": "person", "name": "Carberry, Josiah", "note": "Brown University"}
    [goethe] = find(ann, "gnd", "person", "goethe")
    assert (goethe["pid"], goethe["note"]) == (GND, "1749–1832, Schriftsteller")
    [university] = find(ann, "ror", "organization", "brown")
    assert university == {
        "pid": "https://ror.org/05gq02987",
        "kind": "organization",
        "name": "Brown University",
        "note": "Providence, United States",
    }
    exact, journal, other = find(ann, "journals", "journal", "findings")
    assert (exact["name"], other["name"]) == ("Findings", "Findings & Conclusions")
    assert journal["note"] == "0378-5955 2434-561X, Findings Press"
    assert (journal["pid"], journal["name"]) == ("urn:issn:0378-5955", "Journal of Findings")
    # An identifier finds its entry
    assert find(ann, "orcid", "person", "0000-0002-1825-0097")[0]["name"] == "Carberry, Josiah"
    assert find(ann, "gnd", "person", "https://d-nb.info/gnd/11") == []


def test_places_need_a_key(app: RunningApp, ann: TestClient) -> None:
    parameters = {"source": "geonames", "kind": "place", "text": "Bonn"}
    assert "GeoNames" not in [source["label"] for source in ann.get(f"{PLUGIN}/sources").json()]
    assert ann.get(f"{PLUGIN}/libraries/local/found", params=parameters).status_code == 400


def test_searches_cannot_be_changed_by_the_text(app: RunningApp, ann: TestClient) -> None:
    requests: list[httpx2.Request] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, json={})

    app.core.web.answer_with(answer)
    find(ann, "orcid", "person", 'a:* Or (b) "c')
    asked = [request for request in requests if "expanded" in request.url.path][-1]
    assert asked.url.params["q"] == " AND ".join(f"given-and-family-names:{word}" for word in ("a", "or", "b", "c"))
    parameters = {"source": "orcid", "kind": "person", "text": "*"}
    assert ann.get(f"{PLUGIN}/libraries/local/found", params=parameters).status_code == 400


def test_services_that_do_not_answer(app: RunningApp, ann: TestClient) -> None:
    app.core.web.answer_with(lambda request: httpx2.Response(403))
    add(ann, "local", ORCID)
    time.sleep(0.2)
    # The printed name is shown, and nothing else is disturbed
    assert rows(ann, "local") == ["Printed, P."]
    parameters = {"source": "orcid", "kind": "person", "text": "x"}
    assert ann.get(f"{PLUGIN}/libraries/local/found", params=parameters).status_code == 502


def test_facts(app: RunningApp, ann: TestClient) -> None:
    [(_, authorities)] = app.core.services.all(Authorities)
    university = "https://ror.org/05gq02987"
    find(ann, "gnd", "person", "goethe")
    find(ann, "orcid", "person", "Carberry")
    find(ann, "ror", "organization", "brown")
    facts = authorities.facts([GND, ORCID, university, "https://d-nb.info/gnd/11"])
    shown = {
        pid: [(fact.subject, fact.predicate.replace("#", "/").rpartition("/")[2], fact.object) for fact in found]
        for pid, found in facts.items()
    }
    writer, weimar = "https://d-nb.info/gnd/4053309-8", "https://d-nb.info/gnd/4065105-8"
    providence = "https://sws.geonames.org/5224151/"
    assert shown == {
        GND: [
            ("", "birthDate", "1749-08-28"),
            ("", "deathDate", "1832-03-22"),
            ("", "hasOccupation", writer),
            (writer, "label", "Schriftsteller"),
            ("", "workLocation", weimar),
            (weimar, "label", "Weimar"),
        ],
        ORCID: [("", "affiliation", "Brown University")],
        university: [
            ("", "location", providence),
            (providence, "label", "Providence"),
            (providence, "addressCountry", "United States"),
        ],
    }


def test_entries_from_before_facts_are_fetched_again(app: RunningApp, ann: TestClient) -> None:
    add(ann, "local", GND)
    wait_for(ann, "local", ["Goethe, Johann Wolfgang von"])
    [(_, authorities)] = app.core.services.all(Authorities)
    file = authorities._records._database  # type: ignore[attr-defined]
    with file.write() as connection:
        connection.execute("UPDATE records SET facts = '[]', due = 0 WHERE pid = ?", (GND,))
    assert authorities.facts([GND]) == {}
    authorities.names([GND])
    for _ in range(200):
        if authorities.facts([GND]):
            break
        time.sleep(0.05)
    assert authorities.facts([GND])


@pytest.mark.parametrize(
    ("text", "datatype"),
    [
        ("1749-08-28", "date"),
        ("1749-08", "gYearMonth"),
        ("1749", "gYear"),
        ("1749-02-30", None),
        ("0000", None),
        ("-0427", None),
        ("ca. 1700", None),
        ("174", None),
        ("1749-08-28-01", None),
        ("", None),
    ],
)
def test_dates(text: str, datatype: str | None) -> None:
    found = [fact.datatype.rpartition("#")[2] for fact in date_fact(BORN, text)]
    assert found == ([datatype] if datatype else [])
