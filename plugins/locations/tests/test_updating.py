import json
import sys
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

ITEMS = "/api/v1/plugins/references/libraries"
LOCATIONS = "/api/v1/plugins/locations/libraries"
SAME_AS = "http://www.w3.org/2002/07/owl#sameAs"
GND = "https://d-nb.info/gnd/118575147"
OTHER_GND = "https://d-nb.info/gnd/2"
VIAF = "https://viaf.org/viaf/1"

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", plugin_dirs=directories)
    for library, kind in (("one", "local"), ("two", "local"), ("three", "local"), ("remote", "remote")):
        app.core.libraries.add(library, library.title(), kind)
        app.core.access.set_library(app.core.access.add_project(library).id, library)
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    client = app.add_user("ann", "one", Right.EDIT)
    for library in ("two", "three", "remote"):
        allow(app, library, Right.EDIT)
    return client


def allow(app: RunningApp, library: str, right: Right) -> None:
    access = app.core.access
    access.set_member(access.find_project(library).id, access.find_user("ann").id, right)


def person(family: str, given: str | None = None, *pids: str) -> Json:
    return {"role": "author", "family": family, "given": given, "pids": list(pids)}


def write(client: TestClient, library: str, change: Json) -> None:
    [result] = client.post(f"{ITEMS}/{library}/items", json=[change]).json()
    assert result["status"] == "saved", result


def add(client: TestClient, library: str, fields: Json | None = None, **more: Any) -> None:
    """Add a copy. All are related to the one in the library `one`."""
    statements = [] if library == "one" else [{"predicate": SAME_AS, "kind": "item", "object": "one/A"}]
    write(
        client,
        library,
        {"key": "A", "type": "book", "statements": statements, **more, "fields": {"title": "T", **(fields or {})}},
    )


def read(client: TestClient, library: str) -> Json:
    found: Json = client.get(f"{ITEMS}/{library}/items/A").json()
    return found


def change(app: RunningApp, client: TestClient, library: str, fields: Json | None = None, **more: Any) -> None:
    app.settle()
    write(client, library, {"key": "A", "version": read(client, library)["version"], "fields": fields or {}, **more})
    app.settle()


def rows(client: TestClient, library: str = "one") -> dict[str, Json]:
    response = client.get(f"{LOCATIONS}/{library}/items/A/copies")
    assert response.status_code == 200, response.text
    return {row["id"]: row for row in response.json()["rows"]}


def suggestion(client: TestClient, field: str) -> tuple[str, str | None]:
    """The reason, and the library with the suggested value."""
    found = client.get(f"{LOCATIONS}/one/items/A/copies").json()
    [row] = [row for row in found["rows"] if row["id"] == field]
    number = row["suggested"]
    return row["reason"], None if number is None else found["items"][number]["library"]


def states(client: TestClient) -> tuple[dict[str, tuple[list[str], list[str]]], Json]:
    found = client.get(f"{LOCATIONS}/one/items/A/locations").json()
    return {
        each["item"]["library"]: (
            [name["name"] for name in each["state"]["outdated"]],
            [name["name"] for name in each["state"]["differs"]],
        )
        for each in found["entries"]
    }, found["difference"]


def request(client: TestClient, choices: dict[str, str] | None = None, **more: Any) -> Json:
    """What the window would send: all suggestions, or a library for each field."""
    found = client.get(f"{LOCATIONS}/one/items/A/copies").json()
    libraries = [each["library"] for each in found["items"]]
    chosen = {row["id"]: row["suggested"] for row in found["rows"] if row["suggested"] is not None}
    if choices is not None:
        chosen = {field: libraries.index(library) for field, library in choices.items()}
    return {
        "items": [{name: each[name] for name in ("library", "key", "version")} for each in found["items"]],
        "update": list(range(len(libraries))),
        "choices": chosen,
        **more,
    }


def update(client: TestClient, wanted: Json, status: int = 200) -> Json:
    response = client.post(f"{LOCATIONS}/one/items/A/update", json=wanted)
    assert response.status_code == status, response.text
    result: Json = response.json()
    return result


def test_last_change_wins_and_undo(app: RunningApp, ann: TestClient) -> None:
    add(ann, "one", {"place": "Reinbek", "publisher": "Rowohlt"}, tags=["mine"])
    add(ann, "two", {"place": "Reinbek", "publisher": "Rowohlt"})
    app.settle()
    assert states(ann)[0] == {"one": ([], []), "two": ([], [])}
    change(app, ann, "two", {"place": "Opladen"})
    change(app, ann, "one", tags=["other"])  # This is later, but changes nothing that is compared
    change(app, ann, "one", {"publisher": "Rororo"})
    found, difference = states(ann)
    assert found == {"one": (["place"], []), "two": (["publisher"], [])}
    assert (difference["fields"], difference["suggested"], difference["can_update"]) == (2, 2, True)
    assert suggestion(ann, "place") == ("newest", "two")
    before = {library: read(ann, library)["fields"] for library in ("one", "two")}

    result = update(ann, request(ann))
    assert (result["updated"], result["problems"]) == (2, [])
    assert read(ann, "one")["fields"] == read(ann, "two")["fields"]
    assert (read(ann, "one")["fields"]["place"], read(ann, "one")["tags"]) == ("Opladen", ["other"])
    app.settle()
    assert rows(ann) == {}

    failed = ann.post(f"{LOCATIONS}/one/restoration", json={name: result[name] for name in ("former", "notes")})
    assert failed.json() == {"failed": []}
    app.settle()
    assert {library: read(ann, library)["fields"] for library in ("one", "two")} == before
    assert states(ann)[0] == found, "What was known about the values is restored too"


def test_independent_changes(app: RunningApp, ann: TestClient) -> None:
    for library in ("one", "two", "three"):
        add(ann, library, {"series": "rororo"})
    app.settle()
    states(ann)
    change(app, ann, "one", {"series": "rororo studium"})
    assert suggestion(ann, "series") == ("newest", "one")
    change(app, ann, "two", {"series": "rororo 1"})
    assert suggestion(ann, "series") == ("changed_twice", None)
    assert states(ann)[0]["three"] == ([], ["series"])
    assert update(ann, request(ann))["updated"] == 0, "Without a choice, the copies stay as they are"
    update(ann, request(ann, {"series": "three"}))
    assert read(ann, "one")["fields"]["series"] == "rororo"
    change(app, ann, "two", {"series": "New"})
    assert suggestion(ann, "series") == ("newest", "two")


def test_removed_missing_and_complete(app: RunningApp, ann: TestClient) -> None:
    add(ann, "one", {"place": "Reinbek", "volume": "5", "date": "1972"})
    add(ann, "two", {"place": "Reinbek", "volume": "15", "date": "1972-05", "series": "S"})
    app.settle()
    assert suggestion(ann, "series") == ("missing", "two")
    assert suggestion(ann, "date") == ("complete", "two")
    assert suggestion(ann, "volume") == ("different", None)
    assert states(ann)[0] == {"one": (["series"], ["volume", "date"]), "two": ([], ["volume"])}
    change(app, ann, "one", {"place": ""})
    assert suggestion(ann, "place") == ("removed", "one")
    update(ann, request(ann, {"place": "one"}))
    assert "place" not in read(ann, "two")["fields"]


def test_linked_names_come_first(app: RunningApp, ann: TestClient) -> None:
    add(ann, "one", {"publisher": "Rowohlt"}, creators=[person("Luhmann", "Niklas", GND)])
    add(ann, "two", {"publisher": "Rowohlt"}, creators=[person("Luhmann", "N.")])
    app.settle()
    change(app, ann, "two", {"publisher": "Suhrkamp"})
    change(app, ann, "one", pids={"publisher": [OTHER_GND]})
    change(app, ann, "two", {"publisher": "Suhrkamp Verlag"})
    assert suggestion(ann, "creators") == ("linked", "one")
    assert suggestion(ann, "publisher") == ("linked", "one")
    [value, _] = rows(ann)["creators"]["values"]
    assert value["persons"][0]["pids"] == [GND]
    update(ann, request(ann))
    assert [each["pids"] for each in read(ann, "two")["creators"]] == [[GND]]
    assert read(ann, "two")["pids"] == {"publisher": [OTHER_GND]}


def test_links_are_combined_or_left_out(app: RunningApp, ann: TestClient) -> None:
    add(ann, "one", creators=[person("Luhmann", "Niklas", GND)])
    add(ann, "two", creators=[person("Luhmann", "Niklas", VIAF)])
    add(ann, "three", creators=[person("Luhmann", "Niklas")])
    app.settle()
    assert states(ann)[0] == dict.fromkeys(("one", "two", "three"), (["creators"], []))
    update(ann, request(ann))
    for library in ("one", "two", "three"):
        assert set(read(ann, library)["creators"][0]["pids"]) == {GND, VIAF}
    change(app, ann, "one", creators=[person("Luhmann", "Niklas")])
    assert suggestion(ann, "creators")[0] == "linked"
    update(ann, request(ann, {"creators": "one"}))
    assert read(ann, "two")["creators"][0]["pids"] == [], "The user does not want the links"


def test_other_entries_of_the_same_file(app: RunningApp, ann: TestClient) -> None:
    add(ann, "one", creators=[person("Luhmann", "Niklas", GND)])
    add(ann, "two", creators=[person("Luhmann", "Niklas", OTHER_GND)])
    assert suggestion(ann, "creators") == ("other_entries", None)
    update(ann, request(ann, {"creators": "two"}))
    assert read(ann, "one")["creators"][0]["pids"] == [OTHER_GND]


def test_a_library_with_other_fields(app: RunningApp, ann: TestClient) -> None:
    add(ann, "one", {"publisher": "Rowohlt", "place": "Reinbek"}, creators=[person("Luhmann", "Niklas", GND)])
    add(ann, "remote", creators=[person("Luhmann", "Niklas", GND)])
    app.settle()
    assert list(rows(ann)) == ["publisher"], "The simulated system has no field for the place"
    update(ann, request(ann))
    assert read(ann, "remote")["fields"]["publisher"] == "Rowohlt"
    assert states(ann)[0] == {"one": ([], []), "remote": ([], [])}


def test_other_type(app: RunningApp, ann: TestClient) -> None:
    add(ann, "one", {"series": "S"})
    write(
        ann,
        "two",
        {
            "key": "A",
            "type": "journalArticle",
            "fields": {"title": "T", "publicationTitle": "Journal", "extra": "Mine"},
            "statements": [{"predicate": SAME_AS, "kind": "item", "object": "one/A"}],
        },
    )
    assert suggestion(ann, "type") == ("different", None)
    update(ann, request(ann, {"type": "one"}))
    found = read(ann, "two")
    assert (found["type"], found["fields"]["title"]) == ("book", "T")
    assert found["fields"]["extra"] == "Mine\npublicationTitle: Journal", "Nothing is lost"


def test_leave_different(app: RunningApp, ann: TestClient) -> None:
    add(ann, "one", {"series": "X"})
    add(ann, "two", {"series": "Y"})
    app.settle()
    result = update(ann, request(ann, {}, left=["series"]))
    assert result["updated"] == 0
    assert rows(ann) == {}
    _, difference = states(ann)
    assert [each["name"] for each in difference["left"]] == ["series"]
    assert ann.post(f"{LOCATIONS}/one/items/A/new-comparison").status_code == 204
    assert list(rows(ann)) == ["series"]
    update(ann, request(ann, {}, left=["series"]))
    change(app, ann, "one", {"series": "Z"})
    assert list(rows(ann)) == ["series"], "The decision was about another value"


def test_rights(app: RunningApp, ann: TestClient) -> None:
    add(ann, "one", {"place": "Reinbek"})
    add(ann, "two", {"place": "Opladen"})
    add(ann, "three", {"place": "Reinbek"})
    app.settle()
    allow(app, "two", Right.VIEW)
    allow(app, "three", Right.VIEW)
    result = update(ann, request(ann, {"place": "two"}))
    assert result["updated"] == 1
    assert (read(ann, "one")["fields"]["place"], read(ann, "three")["fields"]["place"]) == ("Opladen", "Reinbek")
    app.settle()
    found, difference = states(ann)
    assert found == {"one": ([], []), "two": ([], []), "three": (["place"], [])}
    assert difference["can_update"] is False
    allow(app, "one", Right.VIEW)
    update(ann, request(ann, {"place": "three"}), status=403)
    assert ann.post(f"{LOCATIONS}/one/items/A/new-comparison").status_code == 403


def test_hidden_libraries_are_not_mentioned(app: RunningApp, ann: TestClient) -> None:
    add(ann, "one", {"place": "Reinbek"})
    add(ann, "two", {"place": "Secret place"})
    app.settle()
    access = app.core.access
    access.set_member(access.find_project("two").id, access.find_user("ann").id, None)
    found = ann.get(f"{LOCATIONS}/one/items/A/locations")
    assert found.json()["difference"] is None
    assert "Secret" not in found.text


def test_conflict(app: RunningApp, ann: TestClient) -> None:
    add(ann, "one", {"place": "Reinbek"})
    add(ann, "two")
    wanted = request(ann)
    change(app, ann, "two", {"publisher": "Rowohlt"})
    update(ann, wanted, status=409)
    assert "place" not in read(ann, "two")["fields"]
    broken = request(ann)
    update(ann, {**broken, "choices": {"place": 7}}, status=400)
    update(ann, {**broken, "choices": {"nothing": 0}}, status=400)


def test_undo_spares_later_changes(app: RunningApp, ann: TestClient) -> None:
    add(ann, "one", {"place": "Reinbek"})
    add(ann, "two")
    result = update(ann, request(ann))
    change(app, ann, "two", {"place": "Opladen"})
    body = {name: result[name] for name in ("former", "notes")}
    failed = ann.post(f"{LOCATIONS}/one/restoration", json=body).json()["failed"]
    assert len(failed) == 1
    assert read(ann, "two")["fields"]["place"] == "Opladen"
    assert suggestion(ann, "place") == ("newest", "two")


def test_notes_contain_no_content_and_disappear(app: RunningApp, ann: TestClient) -> None:
    add(ann, "one", {"place": "Reinbek"})
    add(ann, "two", {"place": "Reinbek"})
    app.settle()
    with app.core.database.read() as connection:
        stored = connection.execute("SELECT library, fields FROM locations_notes ORDER BY library").fetchall()
    assert [library for library, _ in stored] == ["one", "two"]
    assert "Reinbek" not in json.dumps([fields for _, fields in stored])
    app.core.libraries.delete("two")
    app.settle()
    with app.core.database.read() as connection:
        libraries = connection.execute("SELECT DISTINCT library FROM locations_notes").fetchall()
    assert [library for (library,) in libraries] == ["one"]


def test_rules_for_libraries_without_links(app: RunningApp) -> None:
    deciding = sys.modules["bibliograph_plugins.locations.deciding"]
    part = sys.modules["bibliograph.plugin_api"].ComparedPart("publisher")

    def decide(*values: tuple[str, str, bool], seen: list[dict[str, int]] | None = None) -> Any:
        cells = {
            number: deciding.Cell((deciding.Name(text, pids=(pid,) if pid else ()),), can_link)
            for number, (text, pid, can_link) in enumerate(values)
        }
        places = [f"library/{number}" for number in cells]
        known = seen or [{place: 1} for place in places]
        return deciding.decide(part, cells, dict(enumerate(known)), places)

    linked = ("Rowohlt", GND, True)
    assert decide(linked, ("Rowohlt", "", False)) is None, "The missing link is no difference"
    found = decide(linked, ("rowohlt", "", False))
    assert (found.reason, found.suggested, found.is_clear, found.outdated()) == ("linked", 0, True, [1])
    found = decide(linked, ("Suhrkamp", "", True), seen=[{"library/0": 1}, {"library/0": 1, "library/1": 1}])
    assert (found.reason, found.is_clear, found.newer) == ("linked", False, 1), "Newer, but another name"
    found = decide(linked, ("Rowohlt", "", True), seen=[{"library/0": 1}, {"library/0": 1, "library/1": 1}])
    assert (found.reason, found.is_clear) == ("linked", False), "Somebody has removed the link"
    assert decide(("Rowohlt", "", True), ("rowohlt", "", True)).reason == "different"
