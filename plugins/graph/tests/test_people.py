"""Who has created and changed items, in the knowledge graph."""

from collections.abc import Collection, Iterable, Mapping
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.library_api import ObjectKind, Statement
from bibliograph.people import KnownPerson, PeopleDirectory, PeopleFacts
from bibliograph.private_predicates import CREATED_BY, MODIFIED_BY
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

PLUGINS = "/api/v1/plugins"
ITEMS = f"{PLUGINS}/references/libraries/books/items"
SETTINGS = f"{PLUGINS}/access_admin/plugin-settings"
ORCID = "https://orcid.org/0000-0002-1825-0097"
ACCOUNT = "http://xmlns.com/foaf/0.1/account"

Json = dict[str, Any]


class Web(PeopleDirectory, PeopleFacts):
    """What a plugin could know about users."""

    def __init__(self) -> None:
        self.addresses: dict[str, str] = {}

    def describe(self, people: Collection[str]) -> Mapping[str, KnownPerson]:
        return {user: KnownPerson("", address, user) for user, address in self.addresses.items() if user in people}

    def facts(self, addresses: Mapping[str, str]) -> Iterable[Statement]:
        for user in self.addresses.keys() & addresses.keys():
            yield Statement(subject=ORCID, predicate=ACCOUNT, kind=ObjectKind.IRI, object=addresses[user])


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    app = start_app("graph", "access_admin", "relations", "authorities")
    response = app.login("admin").put(f"{SETTINGS}/graph", json={"base": "https://library.example.org/"})
    assert response.status_code < 300, response.text
    return app


@pytest.fixture
def mia(app: RunningApp) -> TestClient:
    return app.add_user("mia", "books", Right.MANAGE)


def save(client: TestClient, key: str, **change: Any) -> None:
    found = client.get(f"{ITEMS}/{key}")
    version = found.json()["version"] if found.status_code == 200 else 0
    [result] = client.post(ITEMS, json=[{"key": key, "type": "book", "version": version, **change}]).json()
    assert result["status"] == "saved", result


def rows(client: TestClient, text: str, *, private: bool = True) -> list[tuple[str, ...]]:
    body = {"text": text, "libraries": ["books"], "private": private}
    response = client.post(f"{PLUGINS}/graph/queries", json=body)
    assert response.status_code == 200, response.text
    return sorted(tuple(cell["text"] for cell in row) for row in response.json()["rows"])


PEOPLE = (
    "SELECT ?title ?how ?name { ?a ?how ?who ; dcterms:title ?title . ?who a foaf:OnlineAccount ; foaf:name ?name }"
)


def test_triples(app: RunningApp, mia: TestClient) -> None:
    ann = app.add_user("ann", "books", Right.EDIT)
    save(mia, "A", fields={"title": "A"})
    for title in ("A1", "A2"):
        save(ann, "A", fields={"title": title})
    save(ann, "B", fields={"title": "B"})
    assert rows(mia, PEOPLE) == [
        ("A2", CREATED_BY, "mia"),
        ("A2", MODIFIED_BY, "ann"),
        ("B", CREATED_BY, "ann"),
    ]
    user = app.core.access.find_user("ann").id
    address = f"https://library.example.org/#user:{user}"
    item = mia.get(f"{ITEMS}/A").json()
    dated = f"SELECT ?time {{ <A> bg:modifiedBy <{address}> {{| dcterms:date ?time |}} }}"
    [[time]] = rows(mia, dated)
    assert time == item["modified"].replace("+00:00", "Z")
    since = "FILTER(?t > '2026-01-01T00:00:00Z'^^xsd:dateTime)"
    assert len(rows(mia, f"SELECT ?a {{ ?a bg:modifiedBy ?b {{| dcterms:date ?t |}} {since} }}")) == 1

    # Without the right, or without asking for it, nothing is found
    assert rows(mia, "SELECT ?who { ?a bg:createdBy ?who }", private=False) == []
    assert rows(mia, "SELECT ?a { ?a a foaf:OnlineAccount }", private=False) == []
    body = {"text": PEOPLE, "libraries": ["books"], "private": True}
    assert ann.post(f"{PLUGINS}/graph/queries", json=body).status_code == 403
    # Nor does it get out
    written = mia.get(f"{PLUGINS}/graph/libraries/books/items/A", params={"format": "turtle"})
    assert written.status_code == 200 and "user:" not in written.text and "createdBy" not in written.text

    save(mia, "A", trashed=True)
    assert [title for title, _, _ in rows(mia, PEOPLE)] == ["B"]
    assert rows(mia, "SELECT ?name { ?a a foaf:OnlineAccount ; foaf:name ?name }") == [("ann",)]


def test_addresses_follow_the_users(app: RunningApp, mia: TestClient) -> None:
    web = Web()
    app.core.services.add(PeopleDirectory, "test", web)
    app.core.services.add(PeopleFacts, "test", web)
    creator = {"role": "author", "family": "Carberry", "given": "Josiah", "pids": [ORCID]}
    save(mia, "A", fields={"title": "A"}, creators=[creator])
    save(app.add_user("ann", "books", Right.EDIT), "A", fields={"title": "B"})
    who = "SELECT ?who { ?a bg:createdBy ?who }"
    user = app.core.access.find_user("mia").id
    assert rows(mia, who) == [(f"https://library.example.org/#user:{user}",)]
    own = "SELECT ?title { ?a dcterms:creator ?person ; bg:createdBy ?user ; dcterms:title ?title . ?person foaf:account ?user }"
    assert rows(mia, own) == []
    for name in ("mia", "mia_new"):
        web.addresses[user] = f"https://www.zotero.org/{name}"
        assert rows(mia, who) == [(web.addresses[user],)]
        assert rows(mia, own) == [("B",)], "The user is the author"
    app.core.access.update_user(user, "Mia M.", "", is_admin=False)
    assert rows(mia, "SELECT ?name { ?a bg:createdBy/foaf:name ?name }") == [("Mia M.",)]
    assert rows(mia, "SELECT ?a { ?a foaf:account ?b }", private=False) == []
    # Both have used the same account at the other site
    web.addresses[app.core.access.find_user("ann").id] = web.addresses[user]
    save(mia, "A", fields={"title": "C"})
    assert len(rows(mia, "SELECT ?t { ?a bg:modifiedBy ?b {| dcterms:date ?t |} }")) == 1


def test_deleting_the_records(app: RunningApp, mia: TestClient) -> None:
    save(mia, "A", fields={"title": "A"})
    assert len(rows(mia, PEOPLE)) == 1
    assert app.login("admin").put(f"{SETTINGS}/references", json={"people": "delete"}).status_code < 300
    app.settle()
    assert rows(mia, PEOPLE) == []
