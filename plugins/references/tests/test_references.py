"""The tests with the parameter `kind` run for libraries of our own and for those of a (simulated) other system."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.library_api import LibraryStore
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

BASE = "/api/v1/plugins/references/libraries/books"
REMOTE = "/api/v1/plugins/simulated_remote/libraries/books"
ORCID = "https://orcid.org/0000-0002-1694-233X"

Json = dict[str, Any]


@dataclass
class Setup:
    """A library with an editor."""

    app: RunningApp
    ann: TestClient

    def save(self, *changes: Json, client: TestClient | None = None) -> list[Json]:
        response = (client or self.ann).post(f"{BASE}/items", json=list(changes))
        assert response.status_code == 200, response.text
        results: list[Json] = response.json()
        return results

    def add(self, **change: Any) -> Json:
        [result] = self.save({"type": "book", **change})
        assert result["status"] == "saved", result
        item: Json = result["current"]
        return item

    def item(self, key: str) -> Json:
        item: Json = self.ann.get(f"{BASE}/items/{key}").json()
        return item

    def find(self, **query: Any) -> list[Json]:
        response = self.ann.get(f"{BASE}/items", params=query)
        assert response.status_code == 200, response.text
        items: list[Json] = response.json()["items"]
        return items

    def titles(self, **query: Any) -> list[str]:
        return [item["title"] for item in self.find(**query)]


SetUp = Callable[[str], Setup]


@pytest.fixture
def set_up(start_app: StartApp) -> SetUp:
    def start(kind: str) -> Setup:
        directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
        app = start_app("simulated_remote", plugin_dirs=directories)
        app.core.libraries.add("books", "Books", kind)
        app.core.access.set_library(app.core.access.add_project("books").id, "books")
        return Setup(app, app.add_user("ann", "books", Right.EDIT))

    return start


@pytest.fixture(params=["local", "remote"])
def library(request: pytest.FixtureRequest, set_up: SetUp) -> Setup:
    return set_up(request.param)


@pytest.fixture
def remote(set_up: SetUp) -> Setup:
    return set_up("remote")


# Both kinds of libraries


def test_create_change_delete(library: Setup) -> None:
    creators = [
        {"role": "author", "family": "Smith", "given": "J."},
        {"role": "editor", "family": "World Bank"},
    ]
    item = library.add(fields={"title": " A book ", "date": "May 1999"}, creators=creators, tags=["a", "b", "a"])
    assert item["fields"] == {"title": "A book", "date": "May 1999"}
    assert [creator["name"] for creator in item["creators"]] == ["Smith, J.", "World Bank"]
    assert item["creators"][1]["given"] is None
    assert item["tags"] == ["a", "b"]
    [row] = library.find()
    assert (row["creators"], row["year"], row["title"]) == ("Smith, J.", "1999", "A book")

    change = {"key": item["key"], "version": item["version"], "fields": {"title": "New", "date": ""}}
    [result] = library.save(change)
    changed = result["current"]
    assert changed["fields"] == {"title": "New"}
    assert changed["version"] > item["version"]
    assert len(changed["creators"]) == 2, "What is not mentioned stays"
    assert library.item(item["key"]) == changed

    # Nothing has changed, so there is no new version
    [result] = library.save({"key": item["key"], "version": changed["version"], "fields": {"title": "New"}})
    assert result["current"]["version"] == changed["version"]

    versions = {item["key"]: changed["version"]}
    [result] = library.ann.post(f"{BASE}/deleted-items", json=versions).json()
    assert result["status"] == "saved"
    assert library.ann.get(f"{BASE}/items/{item['key']}").status_code == 404
    [result] = library.save({**change, "version": changed["version"]})
    assert result["status"] == "missing"


def test_two_users_change_the_same_item(library: Setup) -> None:
    bob = library.app.add_user("bob", "books", Right.EDIT)
    item = library.add(fields={"title": "Old"})
    base = {"key": item["key"], "version": item["version"]}
    [mine] = library.save({**base, "fields": {"title": "Ann's"}})
    [theirs] = library.save({**base, "fields": {"title": "Bob's"}}, client=bob)
    assert theirs["status"] == "conflict"
    assert theirs["current"] == mine["current"], "The answer contains what the client needs to resolve the conflict"

    again = {**base, "version": theirs["current"]["version"], "fields": {"title": "Bob's"}}
    [theirs] = library.save(again, client=bob)
    assert theirs["status"] == "saved"
    [result] = library.ann.post(f"{BASE}/deleted-items", json={item["key"]: item["version"]}).json()
    assert result["status"] == "conflict"
    assert library.item(item["key"])["fields"]["title"] == "Bob's"


def test_many_items_at_once(library: Setup) -> None:
    changes: list[Json] = [{"type": "book", "fields": {"title": f"Book {number}"}} for number in range(10)]
    changes[4] = {"type": "nonsense"}
    results = library.save(*changes)
    assert [result["status"] for result in results] == ["saved"] * 4 + ["invalid"] + ["saved"] * 5
    assert len(library.find()) == 9
    assert library.titles(sort="title", offset=7, limit=5) == ["Book 8", "Book 9"]


def test_invalid_changes(library: Setup) -> None:
    changes: list[Json] = [
        {},
        {"type": "book", "fields": {"publicationTitle": "x"}},
        {"type": "book", "creators": [{"role": "cook", "family": "x"}]},
        {"type": "book", "creators": [{"role": "author", "family": " "}]},
        {"type": "book", "folders": ["UNKNOWN"]},
        {"type": "note", "parent": "UNKNOWN"},
        {"type": "book", "pids": {"title": [ORCID]}, "fields": {"title": "x"}},
    ]
    results = library.save(*changes)
    assert [result["status"] for result in results] == ["invalid"] * len(changes)
    assert all(result["message"] for result in results)
    for bad in ({"type": "book", "pids": {"publisher": ["no uri"]}}, {"type": "book", "key": "a/b"}, {"typo": 1}):
        assert library.ann.post(f"{BASE}/items", json=[bad]).status_code == 422
    twice = library.ann.post(f"{BASE}/items", json=[{"key": "A", "type": "book"}, {"key": "A", "type": "book"}])
    assert twice.status_code == 400
    assert library.find() == []


def test_notes_belong_to_items(library: Setup) -> None:
    book, note = library.save(
        {"key": "BOOK", "type": "book", "fields": {"title": "A"}},
        {"type": "note", "parent": "BOOK", "fields": {"note": "Text"}},
    )
    assert note["status"] == "saved"
    assert [item["key"] for item in library.find()] == ["BOOK"]
    assert [item["key"] for item in library.find(parent="BOOK")] == [note["key"]]
    [found] = library.ann.get(f"{BASE}/items/BOOK/children").json()
    assert (found["parent"], found["fields"]) == ("BOOK", {"note": "Text"})
    [changed] = library.save({"key": note["key"], "version": note["current"]["version"], "fields": {"note": "Other"}})
    assert (changed["status"], changed["current"]["parent"]) == ("saved", "BOOK")
    library.ann.post(f"{BASE}/deleted-items", json={"BOOK": book["current"]["version"]})
    assert library.ann.get(f"{BASE}/items/{note['key']}").status_code == 404


def test_identifiers_are_replaced_by_names(library: Setup) -> None:
    printed = {"role": "author", "family": "Smith", "given": "J."}
    linked = library.add(
        fields={"title": "Linked", "publisher": "Reclam"},
        creators=[{**printed, "pids": [ORCID]}],
        pids={"publisher": ["urn:uuid:1"]},
    )
    library.add(fields={"title": "Plain"}, creators=[printed])
    assert linked["creators"][0]["name"] == "Smith, J.", "The printed name, as long as nothing else is known"
    assert linked["names"] == {"publisher": "Reclam"}

    for entity in (
        {"pid": ORCID, "kind": "person", "name": "Smith, Zoe"},
        {"pid": "urn:uuid:1", "kind": "publisher", "name": "Philipp Reclam jun.", "note": "Leipzig"},
    ):
        assert library.ann.put(f"{BASE}/entities", json=entity).status_code == 204
    item = library.item(linked["key"])
    assert (item["creators"][0]["name"], item["creators"][0]["given"]) == ("Smith, Zoe", "J.")
    assert (item["names"], item["fields"]["publisher"]) == ({"publisher": "Philipp Reclam jun."}, "Reclam")
    assert [row["creators"] for row in library.find(sort="creators")] == ["Smith, J.", "Smith, Zoe"]
    assert library.titles(pids=ORCID) == ["Linked"]
    assert library.titles(pids="urn:uuid:1") == ["Linked"]

    assert library.ann.delete(f"{BASE}/entities", params={"pid": ORCID}).status_code == 204
    assert library.ann.delete(f"{BASE}/entities", params={"pid": ORCID}).status_code == 404
    [entity] = library.ann.get(f"{BASE}/entities").json()
    assert entity["pid"] == "urn:uuid:1"
    assert library.item(linked["key"])["creators"][0] == {**printed, "pids": [ORCID], "name": "Smith, J."}

    # An identifier belongs to a printed name
    change = {"key": linked["key"], "version": linked["version"], "fields": {"publisher": ""}}
    assert library.save(change)[0]["current"]["pids"] == {}


def test_sorting(library: Setup) -> None:
    for title, date, family in (("Zebra", "2001", "Äbi"), ("Österreich", "1999", "Zuse"), ("Oper", "2010", "Adam")):
        library.add(fields={"title": title, "date": date}, creators=[{"role": "author", "family": family}])
    assert library.titles(sort="title") == ["Oper", "Österreich", "Zebra"]
    assert library.titles(sort="year", descending=True) == ["Oper", "Zebra", "Österreich"]
    assert library.titles(sort="creators") == ["Zebra", "Oper", "Österreich"]


def test_changes_since_a_version(library: Setup) -> None:
    first, second = library.add(), library.add()
    library.ann.post(f"{BASE}/deleted-items", json={first["key"]: first["version"]})
    user = library.app.core.access.find_user("ann")
    content = library.app.core.services.one(LibraryStore).open("books", user)
    changes = content.changes(first["version"])
    assert (changes.items, changes.deleted_items) == ([second["key"]], [first["key"]])
    changes = content.changes(changes.version)
    assert not changes.items and not changes.deleted_items


def test_rights(library: Setup) -> None:
    library.add(fields={"title": "x"})
    viewer = library.app.add_user("bob", "books", Right.VIEW)
    assert viewer.get(f"{BASE}/items").json()["total"] == 1
    assert viewer.post(f"{BASE}/items", json=[]).status_code == 403
    assert library.app.add_user("eve").get(f"{BASE}/items").status_code == 404


# Only our own libraries


def test_built_in_schema(set_up: SetUp) -> None:
    schema = set_up("local").ann.get(BASE).json()["schema"]
    assert len(schema["types"]) > 30
    for language in ("en", "de"):
        labels = schema["labels"][language]
        assert labels["types"].keys() >= schema["types"].keys()
        assert labels["fields"].keys() >= schema["fields"].keys()
        for info in schema["types"].values():
            assert labels["creators"].keys() >= set(info["creators"])
            assert schema["fields"].keys() >= set(info["fields"])


def test_special_fields_fill_the_columns(set_up: SetUp) -> None:
    library = set_up("local")
    library.add(type="case", fields={"caseName": "A v. B", "dateDecided": "1 June 1950"})
    library.add(type="bookSection", fields={"title": "Chapter", "bookTitle": "Book"})
    rows = library.find(sort="title")
    assert [(row["title"], row["year"], row["publication"]) for row in rows] == [
        ("A v. B", "1950", ""),
        ("Chapter", "", "Book"),
    ]


# Only libraries of another system


def test_changes_in_the_other_system_arrive(remote: Setup) -> None:
    content = {"type": "book", "fields": {"title": "Theirs", "unknownField": "x"}}
    assert remote.ann.post(f"{REMOTE}/items/THEIRS", json=content).status_code == 204
    assert remote.find() == []
    remote.ann.post(f"{BASE}/refresh")
    assert remote.titles() == ["Theirs"]
    # The schema does not know the field, but a change must not remove it
    item = remote.item("THEIRS")
    [result] = remote.save({"key": "THEIRS", "version": item["version"], "fields": {"title": "Ours"}})
    assert result["current"]["fields"] == {"title": "Ours", "unknownField": "x"}
    [stored] = remote.ann.get(f"{REMOTE}/items").json()
    assert stored["content"]["fields"] == {"title": "Ours", "unknownField": "x"}

    remote.ann.post(f"{REMOTE}/deleted-items/THEIRS")
    remote.ann.post(f"{BASE}/refresh")
    assert remote.find() == []


def test_conflict_with_the_other_system(remote: Setup) -> None:
    item = remote.add(fields={"title": "Old"})
    remote.ann.post(f"{REMOTE}/items/{item['key']}", json={"type": "book", "fields": {"title": "Theirs"}})
    change = {"key": item["key"], "version": item["version"], "fields": {"title": "Ours"}}
    [result] = remote.save(change)
    assert result["status"] == "conflict"
    assert result["current"]["fields"]["title"] == "Theirs"
    [result] = remote.save({**change, "version": result["current"]["version"]})
    assert result["status"] == "saved"

    remote.ann.post(f"{REMOTE}/deleted-items/{item['key']}")
    [result] = remote.save({**change, "version": result["current"]["version"], "fields": {"title": "Again"}})
    assert result["status"] == "missing"


def test_several_identifiers(library: Setup) -> None:
    first, second, publisher = "urn:uuid:8", "urn:uuid:9", "urn:uuid:1"
    creator = {"role": "author", "family": "Smith", "given": "J."}
    content = {"fields": {"title": "A", "publisher": "Reclam"}, "pids": {"publisher": [publisher, "urn:uuid:2"]}}
    item = library.add(**content, creators=[{**creator, "pids": [first, second, first]}])
    item = library.item(item["key"])
    assert (item["creators"][0]["pids"], item["creators"][0]["name"]) == ([first, second], "Smith, J.")
    assert item["pids"] == {"publisher": [publisher, "urn:uuid:2"]}
    for pids in (second, [publisher, "urn:uuid:3"]):
        assert library.titles(pids=pids) == ["A"]

    # The first name that is known is shown, and all are found
    library.ann.put(f"{BASE}/entities", json={"pid": second, "kind": "person", "name": "Smith, Jane"})
    assert library.item(item["key"])["creators"][0]["name"] == "Smith, Jane"
    library.ann.put(f"{BASE}/entities", json={"pid": first, "kind": "person", "name": "Jones, Jane"})
    assert library.item(item["key"])["creators"][0]["name"] == "Jones, Jane"
    library.add(fields={"title": "B"}, creators=[{**creator, "family": "Kent"}])
    assert library.titles(sort="creators") == ["A", "B"]
    [result] = library.save(
        {"key": item["key"], "version": item["version"], "creators": [{**creator, "pids": [second, first]}]}
    )
    assert result["current"]["creators"][0]["name"] == "Smith, Jane"
    assert library.titles(sort="creators") == ["B", "A"]

    [result] = library.save({"key": item["key"], "version": result["current"]["version"], "pids": {"publisher": []}})
    assert result["current"]["pids"] == {}
    assert library.titles(pids=publisher) == []


def test_identifiers_stay_here(remote: Setup) -> None:
    printed = {"role": "author", "family": "Smith", "given": "J."}
    item = remote.add(
        fields={"title": "A", "publisher": "Reclam"},
        creators=[{**printed, "pids": [ORCID]}, {"role": "author", "family": "Doe", "pids": ["urn:uuid:2"]}],
        pids={"publisher": ["urn:uuid:1"]},
    )
    # Another title, another first author, and Smith is second now
    creators = [{"role": "author", "family": "Roe"}, printed]
    content = {"type": "book", "fields": {"title": "B", "publisher": "Reclam"}, "creators": creators}
    remote.ann.post(f"{REMOTE}/items/{item['key']}", json=content)
    remote.ann.post(f"{BASE}/refresh")
    item = remote.item(item["key"])
    assert [creator["pids"] for creator in item["creators"]] == [[], [ORCID]]
    assert item["pids"] == {"publisher": ["urn:uuid:1"]}

    # A change of identifiers only is not sent, so it works even without a connection
    remote.ann.put(f"{REMOTE}/behaviour", json={"offline": True})
    [result] = remote.save({"key": item["key"], "version": item["version"], "pids": {"publisher": []}})
    assert result["status"] == "saved"


def test_other_system_refuses(remote: Setup) -> None:
    results = remote.save(*({"type": "book", "fields": {"title": title}} for title in ("a", "refuse this", "b")))
    assert [result["status"] for result in results] == ["saved", "refused", "saved"]
    assert results[1]["message"] == "Not this title"

    item = results[0]["current"]
    change = {"key": item["key"], "version": item["version"], "fields": {"title": "c"}}
    remote.ann.put(f"{REMOTE}/behaviour", json={"offline": True})
    response = remote.ann.post(f"{BASE}/items", json=[change])
    assert (response.status_code, response.json()["code"]) == (502, "remote_unavailable")
    assert remote.titles(sort="title") == ["a", "b"], "Reading works without a connection"

    remote.ann.put(f"{REMOTE}/behaviour", json={"read_only": True})
    assert remote.ann.post(f"{BASE}/items", json=[change]).status_code == 403
    assert remote.ann.get(BASE).json()["can_edit"] is False


@pytest.mark.parametrize(("kind", "system"), [("local", ""), ("remote", "Simulated system")])
def test_info_for_users(set_up: SetUp, kind: str, system: str) -> None:
    setup = set_up(kind)
    setup.add(fields={"title": "Title"})
    setup.add(fields={"title": "In the trash"}, trashed=True)
    assert setup.ann.get(f"{BASE}/info").json() == {
        "system": system,
        "web_page": "",
        "items": 1,
        "can_edit": True,
        "can_add_files": kind == "remote",
        "has_identifiers": True,
    }
    assert setup.app.add_user("eve").get(f"{BASE}/info").status_code == 404


def test_provider_is_missing(set_up: SetUp) -> None:
    library = set_up("unknown")
    response = library.ann.get(BASE)
    assert (response.status_code, response.json()["code"]) == (503, "library_unavailable")
    assert library.ann.get(f"{BASE}/info").status_code == 503


def test_libraries_without_files(set_up: SetUp) -> None:
    setup = set_up("local")
    item = setup.add(fields={"title": "Title"})
    assert not setup.ann.get(BASE).json()["can_add_files"]
    assert setup.ann.get(f"{BASE}/items/{item['key']}/file").status_code == 404
    response = setup.ann.post(f"{BASE}/items/{item['key']}/files", params={"name": "a.txt"}, content=b"text")
    assert response.status_code == 400, response.text
    response = setup.ann.put(f"{BASE}/items/{item['key']}/file", params={"seen": "0"}, content=b"text")
    assert response.status_code == 400, response.text


def test_libraries_with_files(set_up: SetUp) -> None:
    setup = set_up("remote")
    item = setup.add(fields={"title": "Title"})
    assert setup.ann.get(BASE).json()["can_add_files"]
    assert setup.ann.get(f"{BASE}/items/{item['key']}/file").status_code == 404
    response = setup.ann.post(f"{BASE}/items/{item['key']}/files", params={"name": "a.txt"}, content=b"text")
    assert response.status_code < 300, response.text
    (child,) = setup.ann.get(f"{BASE}/items/{item['key']}/children").json()
    assert (child["type"], child["fields"]["filename"]) == ("attachment", "a.txt")
    file = f"{BASE}/items/{child['key']}/file"
    opened = setup.ann.get(file)
    assert opened.content == b"text"

    # Another content, only if nobody else has changed it
    seen = opened.headers["etag"].strip('"')
    changed = setup.ann.put(file, params={"seen": seen}, content=b"new")
    assert changed.status_code == 200, changed.text
    opened = setup.ann.get(file)
    assert (opened.content, opened.headers["etag"]) == (b"new", f'"{changed.json()["version"]}"')
    (after,) = setup.ann.get(f"{BASE}/items/{item['key']}/children").json()
    assert after["version"] > child["version"] and after["fields"] == child["fields"]
    late = setup.ann.put(file, params={"seen": seen}, content=b"late")
    assert (late.status_code, late.json()["code"]) == (409, "conflict")
    assert setup.ann.get(file).content == b"new"
    missing = setup.ann.put(f"{BASE}/items/{item['key']}/file", params={"seen": seen}, content=b"x")
    assert missing.status_code == 404


# Statements

CITES = "http://purl.org/spar/cito/cites"
YEAR = "http://www.w3.org/2001/XMLSchema#gYear"


def to_item(key: str, **more: Any) -> Json:
    return {"predicate": CITES, "kind": "item", "object": key, **more}


def period(start: str, end: str) -> list[Json]:
    return [
        {"predicate": f"http://schema.org/{name}", "kind": "text", "object": year, "datatype": YEAR}
        for name, year in (("startDate", start), ("endDate", end))
    ]


def test_statements(library: Setup) -> None:
    about = {"predicate": "http://purl.org/dc/terms/subject", "kind": "iri", "object": "http://example.org/x"}
    remark = {"predicate": "http://example.org/remark", "kind": "text", "object": "Schön", "language": "de"}
    other = {**to_item("B"), "subject": "urn:uuid:1"}
    item = library.add(fields={"title": "A"}, statements=[to_item("B"), about, remark, to_item("B"), other])
    stored = item["statements"]
    assert [each["object"] for each in stored] == ["B", "http://example.org/x", "Schön", "B"], "No repetitions"
    assert [each["subject"] for each in stored] == ["", "", "", "urn:uuid:1"]
    assert stored[2]["language"] == "de"
    assert {each["id"] for each in stored} == {""}
    assert library.item(item["key"]) == item

    # Other changes leave them alone, and the same ones are no change
    [result] = library.save({"key": item["key"], "version": item["version"], "fields": {"title": "New"}})
    assert result["current"]["statements"] == stored
    [again] = library.save({"key": item["key"], "version": result["current"]["version"], "statements": stored})
    assert again["current"]["version"] == result["current"]["version"]
    [result] = library.save({"key": item["key"], "version": again["current"]["version"], "statements": []})
    assert result["current"]["statements"] == []


def test_the_same_statement_in_two_periods(library: Setup) -> None:
    first, second = (to_item("B", qualifiers=period(*years)) for years in (("1990", "1995"), ("2001", "2005")))
    item = library.add(statements=[first, second])
    ids = [each["id"] for each in item["statements"]]
    assert len(set(ids)) == 2
    assert all(each.startswith("urn:uuid:") for each in ids)
    assert [each["object"] for each in item["statements"][1]["qualifiers"]] == ["2001", "2005"]

    # Somebody who does not know the IDs does not change them
    [result] = library.save({"key": item["key"], "version": item["version"], "statements": [second, first]})
    assert [each["id"] for each in result["current"]["statements"]] == ids[::-1]
    # Without qualifiers, both say the same
    plain = [{**each, "qualifiers": []} for each in result["current"]["statements"]]
    [result] = library.save({"key": item["key"], "version": result["current"]["version"], "statements": plain})
    assert [each["id"] for each in result["current"]["statements"]] == [""]


def test_invalid_statements(library: Setup) -> None:
    iri = {"predicate": CITES, "kind": "iri", "object": "http://example.org/x"}
    text = {"predicate": CITES, "kind": "text", "object": "x"}
    for bad in (
        {**iri, "predicate": "cito:cites x"},
        {**iri, "predicate": "cites"},
        {**iri, "object": "no address"},
        {**iri, "language": "en"},
        {**text, "object": " "},
        {**text, "object": "x" * 1001},
        {**text, "language": "en", "datatype": YEAR},
        {**text, "language": "no language"},
        to_item("a/b/c"),
        to_item("B", qualifiers=[{**text, "kind": "item", "object": "?"}]),
    ):
        response = library.ann.post(f"{BASE}/items", json=[{"type": "book", "statements": [bad]}])
        assert response.status_code == 422, bad
    many = [to_item(f"B{number}") for number in range(1001)]
    assert library.ann.post(f"{BASE}/items", json=[{"type": "book", "statements": many}]).status_code == 422
    itself = [{"key": "A", "type": "book", "statements": [to_item(key)]} for key in ("A", "books/A")]
    twice = [to_item(key, id="urn:uuid:1", qualifiers=period("1", "2")) for key in ("B", "C")]
    for change in (*itself, {"type": "book", "statements": twice}):
        [result] = library.save(change)
        assert result["status"] == "invalid", change


def test_items_that_refer_to_others(library: Setup) -> None:
    library.save(
        {"key": "A", "type": "book", "statements": [to_item("B"), to_item("C")]},
        {"key": "B", "type": "book", "statements": [{"predicate": CITES, "kind": "text", "object": "C"}]},
        {"key": "C", "type": "book"},
    )
    content = library.app.core.services.one(LibraryStore).open("books", None)
    assert [item.key for item in content.referring(["B", "books/B"])] == ["A"]
    assert [item.key for item in content.referring(["C"])] == ["A"], "A text is no item"
    library.ann.post(f"{BASE}/deleted-items", json={"C": library.item("C")["version"]})
    assert len(library.item("A")["statements"]) == 2, "The statement stays"
    library.save({"key": "A", "version": library.item("A")["version"], "trashed": True})
    assert content.referring(["B"]) == []
    library.ann.post(f"{BASE}/deleted-items", json={"A": library.item("A")["version"]})
    assert content.referring(["B"]) == []


def test_statements_stay_here(remote: Setup) -> None:
    item = remote.add(fields={"title": "A"}, statements=[to_item("B", qualifiers=period("1990", "1995"))])
    remote.ann.post(f"{REMOTE}/items/{item['key']}", json={"type": "book", "fields": {"title": "B"}})
    remote.ann.post(f"{BASE}/refresh")
    changed = remote.item(item["key"])
    assert (changed["fields"], changed["statements"]) == ({"title": "B"}, item["statements"])
    remote.ann.put(f"{REMOTE}/behaviour", json={"offline": True})
    [result] = remote.save({"key": item["key"], "version": changed["version"], "statements": []})
    assert result["status"] == "saved"
