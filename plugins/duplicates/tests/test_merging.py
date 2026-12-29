from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

ITEMS = "/api/v1/plugins/references/libraries"
FOLDERS = "/api/v1/plugins/folders/libraries"
DUPLICATES = "/api/v1/plugins/duplicates/libraries"
OUTSIDE = "/api/v1/plugins/simulated_remote/libraries"
SAME = "http://www.w3.org/2002/07/owl#sameAs"
DIFFERENT = "http://www.w3.org/2002/07/owl#differentFrom"
REPLACES = "http://purl.org/dc/terms/replaces"
CITES = "http://purl.org/spar/cito/cites"
ORCID = "https://orcid.org/0000-0000-0000-0001"
GND = "https://d-nb.info/gnd/1"

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", plugin_dirs=directories)
    for library, kind in (("local", "local"), ("second", "local"), ("remote", "remote")):
        app.core.libraries.add(library, library.title(), kind)
        app.core.access.set_library(app.core.access.add_project(library).id, library)
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    client = app.add_user("ann", "local", Right.EDIT)
    for library in ("second", "remote"):
        allow(app, library, Right.EDIT)
    return client


def allow(app: RunningApp, library: str, right: Right) -> None:
    access = app.core.access
    access.set_member(access.find_project(library).id, access.find_user("ann").id, right)


def book(key: str, **more: Any) -> Json:
    fields = {"title": "Rechtssoziologie", "date": "1972", **more.pop("fields", {})}
    creators = [{"role": "author", "family": "Luhmann", "given": "Niklas"}]
    return {"key": key, "type": "book", "fields": fields, "creators": creators, **more}


def to(predicate: str, item: str, **more: Any) -> Json:
    return {"predicate": predicate, "kind": "item", "object": item, **more}


def save(client: TestClient, library: str, *items: Json) -> None:
    response = client.post(f"{ITEMS}/{library}/items", json=list(items))
    assert [result["status"] for result in response.json()] == ["saved"] * len(items), response.text


def change(client: TestClient, library: str, key: str, **more: Any) -> None:
    save(client, library, {"key": key, "version": item(client, library, key)["version"], **more})


def item(client: TestClient, library: str, key: str) -> Json:
    response = client.get(f"{ITEMS}/{library}/items/{key}")
    assert response.status_code == 200, response.text
    found: Json = response.json()
    return found


def content(client: TestClient, *places: str) -> list[Json]:
    """The items without versions and times, to compare them."""
    items = [item(client, *place.split("/")) for place in places]
    return [
        {
            name: sorted(value, key=str) if name == "statements" else value
            for name, value in each.items()
            if name not in ("version", "modified")
        }
        for each in items
    ]


def stated(client: TestClient, library: str, key: str) -> set[tuple[str, str]]:
    return {(each["predicate"], each["object"]) for each in item(client, library, key)["statements"]}


def compare(client: TestClient, *places: str) -> Json:
    first, *others = [dict(zip(("library", "key"), place.split("/"), strict=True)) for place in places]
    path = f"{DUPLICATES}/{first['library']}/items/{first['key']}/comparison"
    response = client.post(path, json={"items": others})
    assert response.status_code == 200, response.text
    found: Json = response.json()
    return found


def merge(client: TestClient, *places: str, status: int = 200, **wanted: Any) -> Json:
    items = [{name: each[name] for name in ("library", "key", "version")} for each in compare(client, *places)["items"]]
    return post_merger(client, items, status=status, **wanted)


def post_merger(client: TestClient, items: list[Json], status: int = 200, **wanted: Any) -> Json:
    path = f"{DUPLICATES}/{items[0]['library']}/items/{items[0]['key']}/merger"
    response = client.post(path, json={"items": items, **wanted})
    assert response.status_code == status, response.text
    found: Json = response.json()
    return found


def undo(client: TestClient, merged: Json) -> list[str]:
    response = client.post(f"{DUPLICATES}/local/separation", json={"former": merged["former"]})
    assert response.status_code == 200, response.text
    failed: list[str] = response.json()["failed"]
    return failed


def test_comparison(ann: TestClient) -> None:
    folder = ann.post(f"{FOLDERS}/local/folders", json=[{"name": "Theory"}]).json()[0]["key"]
    save(ann, "local", book("A", fields={"place": "Reinbek", "extra": "Mine"}, tags=["law"], folders=[folder]))
    save(
        ann,
        "local",
        book("B", fields={"publisher": "Rowohlt", "callNumber": "X 1"}),
        {"key": "NOTE", "type": "note", "parent": "B", "fields": {"note": "Read"}},
        {"key": "LINK", "type": "attachment", "parent": "B", "fields": {"url": "https://example.org"}},
    )
    person = {"role": "editor", "family": "Luhmann", "given": "N."}
    save(ann, "remote", {**book("C", fields={"publisher": "Rororo"}), "creators": [person]})
    found = compare(ann, "local/A", "local/B", "remote/C")
    first, second, third = found["items"]
    assert (first["library_name"], first["tags"], first["folders"], first["notes"]) == ("Local", ["law"], [folder], 0)
    assert (second["notes"], second["attachments"], third["can_edit"]) == (1, 1, True)
    rows = {row["id"]: row for row in found["rows"]}
    assert list(rows) == ["creators", "publisher", "place", "local:callNumber", "local:extra"]
    assert [value["text"] for value in rows["publisher"]["values"]] == ["", "Rowohlt", "Rororo"]
    assert rows["publisher"]["chosen"] == 1
    assert rows["publisher"]["labels"]["en"] == "Publisher"
    # The simulated system has no field for the place
    assert rows["place"]["missing"] == {"remote": ["book"]}
    assert [value["can_choose"] for value in rows["local:callNumber"]["values"]] == [True, True, False]
    persons = [[(each["name"], each["role"]) for each in value["persons"]] for value in rows["creators"]["values"]]
    assert persons[0] == [("Luhmann, Niklas", {})]
    assert persons[2] == [("Luhmann, N.", {"en": "Editor"})]
    assert [value["same_as"] for value in rows["creators"]["values"]] == [0, 0, 2]


@pytest.mark.parametrize("library", ["local", "remote"])
def test_merge_within_a_library_and_undo(ann: TestClient, library: str) -> None:
    folders = [ann.post(f"{FOLDERS}/{library}/folders", json=[{"name": name}]).json()[0]["key"] for name in "XY"]
    linked = [{"role": "author", "family": "Luhmann", "given": "Niklas", "pids": [GND]}]
    save(
        ann,
        library,
        book("OTHER", fields={"title": "Something else"}),
        {**book("A", tags=["law"], folders=folders[:1]), "statements": [to(CITES, "OTHER"), to(DIFFERENT, "B")]},
        {
            **book("B", fields={"title": "Rechtssoziologie. Bd. 1", "publisher": "Rowohlt"}, tags=["law", "sociology"]),
            "folders": folders,
            "creators": linked,
        },
        {"key": "NOTE", "type": "note", "parent": "B", "fields": {"note": "Read"}},
    )
    change(ann, library, "B", statements=[to(CITES, "OTHER"), to(CITES, "A"), to(CITES, "second/ELSE")])
    change(ann, library, "OTHER", statements=[to(CITES, "B"), to(CITES, "A")])
    save(ann, "second", book("FAR", statements=[to(CITES, f"{library}/B")]))
    places = [f"{library}/{key}" for key in ("A", "B", "NOTE", "OTHER")] + ["second/FAR"]
    before = content(ann, *places)

    merged = merge(ann, f"{library}/A", f"{library}/B", choices={"title": 1})
    assert merged["libraries"] == [{"name": library.title(), "trashed": 1, "problem": ""}]
    assert merged["related"] == 0
    kept = item(ann, library, "A")
    assert kept["fields"] == {"title": "Rechtssoziologie. Bd. 1", "date": "1972", "publisher": "Rowohlt"}
    assert (kept["tags"], kept["folders"]) == (["law", "sociology"], sorted(folders))
    assert kept["creators"][0]["pids"] == [GND]
    assert stated(ann, library, "A") == {(CITES, "OTHER"), (CITES, "second/ELSE"), (REPLACES, "B")}
    assert item(ann, library, "B")["trashed"]
    assert item(ann, library, "NOTE")["parent"] == "A"
    # Relations of others lead to the item that remains, once
    assert [each["object"] for each in item(ann, library, "OTHER")["statements"]] == ["A"]
    assert stated(ann, "second", "FAR") == {(CITES, f"{library}/A")}

    path = f"{DUPLICATES}/{library}/separation"
    assert ann.post(path, json={"former": merged["former"]}).json() == {"failed": []}
    assert content(ann, *places) == before


def test_merge_across_libraries(app: RunningApp, ann: TestClient) -> None:
    save(ann, "local", book("A", fields={"publisher": "Rowohlt", "place": "Reinbek"}, tags=["mine"]), book("B"))
    save(ann, "remote", book("C", fields={"publisher": "Rororo", "remoteField": "Kept"}, tags=["yours"]))
    save(ann, "second", book("D", fields={"title": "RECHTSSOZIOLOGIE"}), book("E", fields={"extra": "From E"}))
    allow(app, "second", Right.VIEW)
    places = ("local/A", "local/B", "remote/C", "second/D", "second/E")
    before = content(ann, *places)
    merged = merge(ann, *places, takes_over=["remote", "second"])
    assert [(each["name"], each["trashed"]) for each in merged["libraries"]] == [("Local", 1), ("Remote", 0)]
    assert merged["related"] == 4
    assert stated(ann, "local", "A") == {
        (REPLACES, "B"),
        (SAME, "remote/C"),
        (SAME, "second/D"),
        (SAME, "second/E"),
    }
    remote = item(ann, "remote", "C")
    assert remote["fields"] == {**before[2]["fields"], "publisher": "Rowohlt"}
    assert remote["tags"] == ["yours"]
    assert stated(ann, "remote", "C") == {(SAME, "local/A"), (SAME, "second/D"), (SAME, "second/E")}
    assert content(ann, "second/D", "second/E") == before[3:], "The user cannot change this library"
    assert undo(ann, merged) == []
    assert content(ann, *places) == before


def test_other_libraries_are_cleaned_up_too(ann: TestClient) -> None:
    save(ann, "local", book("A", fields={"publisher": "Rowohlt"}))
    save(ann, "second", book("C", fields={"edition": "2"}), book("D", fields={"title": "Other", "place": "Reinbek"}))
    save(ann, "remote", book("F", statements=[to(SAME, "second/C")]))
    merged = merge(ann, "local/A", "second/C", "second/D", kept={"second": "D"})
    # Without the tick, it keeps its values, and gets only what the other one of its library has
    kept = item(ann, "second", "D")
    assert kept["fields"] == {"title": "Other", "date": "1972", "place": "Reinbek", "edition": "2"}
    assert stated(ann, "second", "D") == {(SAME, "local/A"), (REPLACES, "C")}
    assert stated(ann, "local", "A") == {(SAME, "second/D")}
    assert stated(ann, "remote", "F") == {(SAME, "second/D")}
    assert merged["related"] == 2
    # Merging again adds nothing
    version = item(ann, "second", "D")["version"]
    merge(ann, "local/A", "second/D")
    assert item(ann, "second", "D")["version"] == version


def test_other_types(ann: TestClient) -> None:
    save(ann, "local", book("A", fields={"numPages": "300", "ISBN": "1"}))
    article = {"title": "Rechtssoziologie", "date": "1972", "publicationTitle": "Archiv", "pages": "1-3"}
    save(ann, "local", {**book("B"), "type": "journalArticle", "fields": article})
    rows = {row["id"]: row for row in compare(ann, "local/A", "local/B")["rows"]}
    assert rows["type"]["values"][1]["labels"]["en"] == "Journal Article"
    assert rows["publicationTitle"]["missing"] == {"local": ["book"]}
    before = content(ann, "local/A", "local/B")
    merged = merge(ann, "local/A", "local/B", choices={"type": 1})
    kept = item(ann, "local", "A")
    assert (kept["type"], kept["fields"]) == ("journalArticle", article)
    assert undo(ann, merged) == []
    assert content(ann, "local/A", "local/B") == before


def test_links_of_names(ann: TestClient) -> None:
    def persons(*pids: list[str]) -> list[Json]:
        return [{"role": "author", "family": "Luhmann", "given": "Niklas", "pids": each} for each in pids]

    save(ann, "local", {**book("A"), "creators": persons([GND])})
    save(ann, "local", {**book("B"), "creators": persons([ORCID, "https://d-nb.info/gnd/2"])})
    save(ann, "local", {**book("C"), "creators": persons(["https://viaf.org/viaf/1"], [])})
    merge(ann, "local/A", "local/B", "local/C")
    # Another entry of the same file would be another person, and in C the name is there twice
    assert item(ann, "local", "A")["creators"][0]["pids"] == [GND, ORCID]


def test_same_files_are_kept_once(ann: TestClient) -> None:
    save(ann, "local", book("A"), book("B"))

    def attach(parent: str, text: bytes) -> None:
        path = f"{ITEMS}/local/items/{parent}/files"
        response = ann.post(path, params={"name": f"{parent}.txt"}, content=text)
        assert response.status_code < 300, response.text

    attach("A", b"same")
    attach("B", b"same")
    attach("B", b"other")
    merge(ann, "local/A", "local/B")
    assert compare_children(ann, "A") == 2
    assert compare_children(ann, "B") == 1


def compare_children(client: TestClient, key: str) -> int:
    page = client.get(f"{ITEMS}/local/items", params={"parent": key}).json()
    total: int = page["total"]
    return total


def test_what_cannot_be_merged(app: RunningApp, ann: TestClient) -> None:
    note = {"key": "NOTE", "type": "note", "parent": "A", "fields": {"note": "Read"}}
    save(ann, "local", book("A"), book("B"), book("T", trashed=True), note)
    items = [
        {name: each[name] for name in ("library", "key", "version")}
        for each in compare(ann, "local/A", "local/B")["items"]
    ]
    for key, status in (("NOTE", 400), ("T", 404), ("GONE", 404), ("A", 400)):
        response = ann.post(
            f"{DUPLICATES}/local/items/A/comparison", json={"items": [{"library": "local", "key": key}]}
        )
        assert response.status_code == status, (key, response.text)
    post_merger(ann, items, status=400, kept={"local": "ELSE"})
    post_merger(ann, items, status=400, choices={"title": 2})
    # Somebody else changes one of them
    change(ann, "local", "B", fields={"title": "New"})
    before = content(ann, "local/A", "local/B")
    post_merger(ann, items, status=409)
    assert content(ann, "local/A", "local/B") == before
    allow(app, "local", Right.VIEW)
    post_merger(ann, items, status=403)


def test_undo_spares_later_changes(ann: TestClient) -> None:
    save(ann, "local", book("A"), book("B", fields={"publisher": "Rowohlt"}))
    merged = merge(ann, "local/A", "local/B")
    change(ann, "local", "A", tags=["later"])
    [failed] = undo(ann, merged)
    assert "Rechtssoziologie" in failed
    assert item(ann, "local", "A")["tags"] == ["later"]
    assert not item(ann, "local", "B")["trashed"]


def test_a_library_that_does_not_answer(ann: TestClient) -> None:
    save(ann, "local", book("A"), book("B"))
    save(ann, "remote", book("C"), book("D"))
    places = ("local/A", "local/B", "remote/C", "remote/D")
    items = [{name: each[name] for name in ("library", "key", "version")} for each in compare(ann, *places)["items"]]
    assert ann.put(f"{OUTSIDE}/remote/behaviour", json={"offline": True}).status_code < 300
    merged = post_merger(ann, items)
    local, remote = merged["libraries"]
    assert (local["trashed"], local["problem"]) == (1, "")
    assert (remote["trashed"], remote["problem"]) == (0, "The other system cannot be reached")
    assert (SAME, "remote/C") in stated(ann, "local", "A")
    assert ann.put(f"{OUTSIDE}/remote/behaviour", json={}).status_code < 300
    assert not item(ann, "remote", "D")["trashed"]
    # Merging again completes it
    merge(ann, "local/A", "remote/C", "remote/D")
    assert item(ann, "remote", "D")["trashed"]
    assert (SAME, "local/A") in stated(ann, "remote", "C")
