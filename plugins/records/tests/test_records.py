import sys
import time
from pathlib import Path
from typing import Any

import httpx2
import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp, recorded_answers
from fastapi.testclient import TestClient
from sru_marc.testing import answer, field

from conftest import StartApp

RECORDS = "/api/v1/plugins/records"
ITEMS = "/api/v1/plugins/references/libraries"
SAME = "http://schema.org/sameAs"
CROSSREF = "https://api.crossref.org/works/10.1000/first"
OPENALEX = "https://openalex.org/W1000"
DNB = "https://d-nb.info/123456"
GND = "https://d-nb.info/gnd/118540238"
ORCID = "https://orcid.org/0000-0002-1825-0097"

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", plugin_dirs=directories)
    project = app.core.access.add_project("books")
    for library in ("local", "remote"):
        app.core.libraries.add(library, library, library)
        app.core.access.set_library(project.id, library)
    app.core.web.answer_with(recorded_answers(directories))
    return app


def member(app: RunningApp, name: str, right: Right) -> TestClient:
    user = app.core.access.add_user(name, "correct horse")
    app.core.access.set_member(app.core.access.find_project("books").id, user.id, right)
    return app.login(name)


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    return member(app, "ann", Right.EDIT)


def link(address: str, **more: str) -> Json:
    return {"predicate": SAME, "kind": "iri", "object": address, **more}


def save(client: TestClient, library: str = "local", kind: str = "journalArticle", **content: Any) -> str:
    response = client.post(f"{ITEMS}/{library}/items", json=[{"type": kind, **content}])
    [result] = response.json()
    assert result["status"] == "saved", result
    key: str = result["key"]
    return key


def ask(client: TestClient, key: str, route: str, library: str = "local", **params: str) -> Any:
    response = client.get(f"{RECORDS}/libraries/{library}/items/{key}/{route}", params=params)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("library", ["local", "remote"])
def test_links_name_their_database(ann: TestClient, library: str) -> None:
    others = [link("https://d-nb.info/gnd/118540238"), link(OPENALEX, subject="urn:x:y"), link("https://example.org/1")]
    links = [link(CROSSREF), link(OPENALEX), link(DNB)]
    # The other system has no field for a DOI
    fields = {"title": "T"} | ({"DOI": "10.1000/First"} if library == "local" else {})
    key = save(ann, library, fields=fields, statements=[*links, *others])
    found = ask(ann, key, "records", library)
    assert found["doi"] == ("https://doi.org/10.1000/first" if library == "local" else "")
    assert [(each["address"], each["database"]["label"]) for each in found["records"]] == [
        (CROSSREF, "Crossref"),
        (OPENALEX, "OpenAlex"),
        (DNB, "Deutsche Nationalbibliothek"),
    ]
    assert found["can_search"]


def test_an_import_keeps_where_it_comes_from(ann: TestClient) -> None:
    sources = "/api/v1/plugins/sources"
    [first, _] = ann.get(f"{sources}/sources/crossref/items", params={"text": "x"}).json()["items"]
    for library in ("local", "remote"):
        body = {"items": [first["item"]]}
        [key] = ann.post(f"{sources}/libraries/{library}/items", json=body).json()["keys"]
        [record] = ask(ann, key, "records", library)["records"]
        assert record["address"] == CROSSREF


def test_find_by_doi(ann: TestClient) -> None:
    [other] = ask(ann, save(ann, fields={"title": "T", "DOI": "10.1000/first"}), "found", database="crossref")
    assert not other["is_certain"], "The DOI could be wrong"
    key = save(ann, fields={"title": "The first finding", "DOI": "https://doi.org/10.1000/FIRST"})
    [record] = ask(ann, key, "found", database="crossref")
    assert (record["address"], record["is_certain"]) == (CROSSREF, True)
    assert (record["creators"], record["date"], record["details"]) == ("Carberry", "2008-08-14", "Journal of Findings")
    [record] = ask(ann, key, "found", database="openalex")
    assert (record["address"], record["is_certain"]) == (OPENALEX, True)
    # The answer is the same, but it does not have this DOI
    other = save(ann, fields={"title": "T", "DOI": "10.1000/other"})
    [record] = ask(ann, other, "found", database="openalex")
    assert not record["is_certain"]


def test_works_that_crossref_sorts_by_similarity_can_be_certain(app: RunningApp, ann: TestClient) -> None:
    work = {
        "DOI": "10.1000/x",
        "type": "journal-article",
        "title": ["A title"],
        "author": [{"family": "Carberry"}],
        "issued": {"date-parts": [[2008]]},
        "container-title": ["Findings"],
    }
    # Crossref counts everything with one of the words
    message = {"total-results": 100_000, "items": [work]}
    app.core.web.answer_with(lambda request: httpx2.Response(200, json={"message": message}))
    key = save(
        ann,
        fields={"title": "A title", "date": "2008", "publicationTitle": "Findings"},
        creators=[{"role": "author", "family": "Carberry"}],
    )
    [record] = ask(ann, key, "found", database="crossref")
    assert record["is_certain"]


def test_what_databases_are_asked_for(app: RunningApp, ann: TestClient) -> None:
    requests: list[httpx2.Request] = []
    book = "<controlfield tag='001'>123456</controlfield>" + field("245", _a="Titel") + field("250", _a="2. Aufl.")

    def respond(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        found = [] if '"9783161484100"' not in str(request.url.params.get("query")) else [book, book]
        return httpx2.Response(200, text=answer(*found))

    app.core.web.answer_with(respond)

    def queries(kind: str, **content: Any) -> tuple[list[str], list[Json]]:
        requests.clear()
        key = save(ann, kind=kind, **content)
        records = ask(ann, key, "found", database="library_catalogs-dnb")
        return [request.url.params["query"] for request in requests], records

    # Catalogues often have no DOI, so the ISBN is next. It can stand for two printings
    asked, records = queries("book", fields={"DOI": "10.1000/x", "ISBN": "3-16-148410-X, 1"})
    assert asked[-1] == 'NUM="9783161484100"' and len(asked) == 2
    assert [(each["address"], each["details"], each["is_certain"]) for each in records] == [(DNB, "2. Aufl", False)] * 2
    # That of a chapter belongs to the book. Catalogues have few chapters, so there is no search by author and title
    creators = [{"role": "author", "family": "Muster", "given": "Eva"}]
    asked, _ = queries(
        "bookSection",
        fields={"title": "Ein <i>Titel</i>", "ISBN": "9783161484100", "date": "May 1999"},
        creators=creators,
    )
    assert asked == ['WOE="Ein" and WOE="Titel" and WOE="Muster"']
    asked, _ = queries("book", fields={"title": "Ein Titel: Roman", "date": "1999"}, creators=creators)
    assert asked == [
        'TIT="Ein" and TIT="Titel" and PER="Muster"',
        'WOE="Ein" and WOE="Titel:" and WOE="Roman" and WOE="Muster"',
    ]
    asked, _ = queries("book", fields={"title": "Ein Titel"})
    assert asked == ['WOE="Ein" and WOE="Titel"']
    assert queries("book", creators=creators) == ([], [])


def test_title_and_author_are_separate_questions(app: RunningApp, ann: TestClient) -> None:
    requests: list[httpx2.Request] = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        none = {"meta": {"count": 0}, "results": [], "message": {"total-results": 0, "items": []}}
        return httpx2.Response(200, json=none)

    app.core.web.answer_with(respond)
    creators = [{"role": "author", "family": "O|Neill, or"}]
    fields = {"title": "Law, morals & truth: an essay", "date": "1999"}
    key = save(ann, kind="book", fields=fields, creators=creators)
    ask(ann, key, "found", database="openalex")
    assert [request.url.params.get("filter") for request in requests] == [
        "title.search:Law morals truth,raw_author_name.search:O Neill or",
        None,
    ]
    requests.clear()
    ask(ann, key, "found", database="crossref")
    text = "Law, morals & truth: an essay O|Neill, or"
    assert [each.url.params["query.bibliographic"] for each in requests] == [f"{text} 1999", text]


def test_the_best_records_come_first(app: RunningApp, ann: TestClient) -> None:
    def book(number: int, year: str, title: str = "Titel") -> str:
        return (
            f"<leader>00000cam a2200000 c 4500</leader><controlfield tag='001'>{number}</controlfield>"
            + field("100", _a="Muster, Eva")
            + field("245", _a=title)
            + field("264", "1", _c=year)
        )

    books = [book(1000, "1999", "Besprechung"), book(2000, "2005"), book(3000, "1999")]
    app.core.web.answer_with(lambda request: httpx2.Response(200, text=answer(*books)))
    creators = [{"role": "author", "family": "Muster"}]
    key = save(ann, kind="book", fields={"title": "Titel: Roman", "date": "1999"}, creators=creators)

    def found() -> list[tuple[str, bool]]:
        records = ask(ann, key, "found", database="library_catalogs-dnb")
        return [(each["address"].rpartition("/")[2], each["is_certain"]) for each in records]

    assert found() == [("3000", True), ("2000", False), ("1000", False)]
    books.append(book(4000, "1999"))
    assert found() == [("3000", False), ("4000", False), ("2000", False), ("1000", False)]


def test_administrators_sort_the_databases(app: RunningApp) -> None:
    admin = app.login("admin")

    def databases() -> list[str]:
        return [each["id"] for each in admin.get(f"{RECORDS}/databases").json()]

    dnb, k10plus = "library_catalogs-dnb", "library_catalogs-k10plus"
    assert databases() == ["openalex", dnb, k10plus, "crossref"]
    route = "/api/v1/plugins/access_admin/plugin-settings"
    order = {"databases": {"own": [], "enabled": {}, "order": ["crossref", k10plus, "openalex", dnb]}}
    assert admin.put(f"{route}/records", json=order).status_code == 204
    assert databases() == ["crossref", k10plus, "openalex", dnb]
    # One that is switched off keeps its place
    catalogs = {"catalogs": {"own": [], "enabled": {"k10plus": False}}}
    assert admin.put(f"{route}/library_catalogs", json=catalogs).status_code == 204
    assert databases() == ["crossref", "openalex", dnb]
    [settings] = [each for each in admin.get(route).json() if each["plugin"] == "records"]
    names = [entry["values"]["name"] for entry in settings["fields"][0]["entries"]["known"]]
    assert names == ["OpenAlex", "Deutsche Nationalbibliothek", "Crossref"]


def compared(client: TestClient, key: str, address: str) -> dict[str, Json]:
    found = ask(client, key, "comparison", address=address)
    return {f"{each['kind']}-{each['name']}": each for each in found["differences"]}


def test_compare(ann: TestClient) -> None:
    fields = {"title": "The first finding.", "date": "2009", "pages": "1–3", "volume": "5"}
    creators = [{"role": "author", "family": "Carberry", "given": "Josiah", "pids": [GND]}]
    key = save(ann, fields=fields, creators=creators)
    found = compared(ann, key, CROSSREF)
    # Equal, or only written in another way: volume, pages, and the names
    assert set(found) == {
        "links-creators",
        "field-title",
        "field-date",
        "field-publicationTitle",
        "field-issue",
        "field-ISSN",
        "field-DOI",
    }
    assert (found["field-date"]["mine"], found["field-date"]["theirs"]) == ("2009", "2008-08-14")
    assert [name for name, each in found.items() if not each["is_selected"]] == ["field-title", "field-date"]
    # An empty field gets the link of its name too
    assert found["field-publicationTitle"]["parts"] == {
        "field:publicationTitle": {"before": "", "after": "Journal of Findings"},
        "pid:publicationTitle": {"before": [], "after": ["urn:issn:0378-5955"]},
    }
    links = found["links-creators"]
    assert links["links"] == [{"name": "Carberry, Josiah", "pids": [ORCID]}]
    author = {"role": "author", "family": "Carberry", "given": "Josiah"}
    assert links["parts"]["creators"] == {
        "before": [author | {"pids": [GND]}],
        "after": [author | {"pids": [GND, ORCID]}],
    }


def test_compare_names(ann: TestClient) -> None:
    def names(*creators: Json) -> dict[str, Json]:
        key = save(ann, creators=[{"role": "author", **each} for each in creators])
        return {name: each for name, each in compared(ann, key, CROSSREF).items() if name.endswith("creators")}

    # The initial could belong to somebody else, so there is no link alone
    found = names({"family": "Carberry", "given": "J."})
    assert set(found) == {"creators-creators"}
    assert (found["creators-creators"]["mine"], found["creators-creators"]["is_selected"]) == ("Carberry, J.", False)
    # Another entry in the same file stands for another person
    other = "https://orcid.org/0000-0001-5109-3700"
    assert names({"family": "Carberry", "given": "Josiah", "pids": [other]}) == {}
    # Two persons have the same name
    twice = {"family": "Carberry", "given": "Josiah"}
    assert set(names(twice, twice)) == {"creators-creators"}
    # New names keep the links that the library has for the same ones
    found = names({"family": "Carberry", "given": "Josiah", "pids": [GND]}, {"family": "Other"})
    assert list(found) == ["links-creators", "creators-creators"]
    assert found["creators-creators"]["parts"]["creators"]["after"] == [
        {"role": "author", "family": "Carberry", "given": "Josiah", "pids": [GND, ORCID]}
    ]
    assert names()["creators-creators"]["is_selected"]


def test_compare_with_a_catalogue(app: RunningApp, ann: TestClient) -> None:
    record = (
        "<leader>00000cam a2200000 c 4500</leader><controlfield tag='001'>123456</controlfield>"
        + field("020", _a="9783161484100")
        + field("041", _a="ger")
        + field("245", _a="Titel")
        + field("264", "1", _a="Berlin", _b="Verlag", _c="1999")
    )
    requests: list[httpx2.Request] = []
    records = [record]

    def respond(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, text=answer(*records))

    app.core.web.answer_with(respond)
    fields = {"title": "TITEL", "language": "de-DE", "ISBN": "3-16-148410-X", "date": "1999-05", "publisher": "Verlag"}
    key = save(ann, kind="book", fields=fields)
    found = ask(ann, key, "comparison", address=DNB)
    assert requests[-1].url.params["query"] == 'IDN="123456"'
    assert (found["type"], found["page"], found["database"]["label"]) == ("book", DNB, "Deutsche Nationalbibliothek")
    assert [each["name"] for each in found["differences"]] == ["place"]
    chapter = save(ann, kind="bookSection", fields={"title": "Titel"})
    assert ask(ann, chapter, "comparison", address=DNB)["type"] == "book"
    records.clear()
    response = ann.get(f"{RECORDS}/libraries/local/items/{key}/comparison", params={"address": DNB})
    assert response.status_code == 404


def test_addresses_that_are_none(app: RunningApp, ann: TestClient) -> None:
    def refuse(request: httpx2.Request) -> httpx2.Response:
        raise AssertionError(request.url)

    app.core.web.answer_with(refuse)
    key = save(ann, fields={"title": "T"})
    for address in (
        "https://d-nb.info/gnd/118540238",
        'https://d-nb.info/1" or IDN="2',
        "https://d-nb.info/",
        "https://openalex.org/A1",
        "https://openalex.org/W1/../../x",
        "https://example.org/W1",
        "https://api.crossref.org/works/../members",
        "https://api.crossref.org/members/10.1000/x",
        "https://doi.org/10.1000/first",
        "",
    ):
        response = ann.get(f"{RECORDS}/libraries/local/items/{key}/comparison", params={"address": address})
        assert response.status_code == 400, address


def test_mistakes_and_rights(app: RunningApp, ann: TestClient) -> None:
    key = save(ann, fields={"title": "T", "DOI": "10.1000/first"})
    bob = member(app, "bob", Right.VIEW)
    route = f"{RECORDS}/libraries/local/items/{key}"
    assert bob.get(f"{route}/records").status_code == 200
    assert bob.get(f"{route}/comparison", params={"address": CROSSREF}).status_code == 200
    assert bob.get(f"{route}/found", params={"database": "crossref"}).status_code == 403
    assert ann.get(f"{route}/found", params={"database": "unknown"}).status_code == 400
    assert ann.get(f"{RECORDS}/libraries/local/items/UNKNOWN/records").status_code == 404
    assert app.client.get(f"{route}/records").status_code == 401
    labels = [each["label"] for each in ann.get(f"{RECORDS}/databases").json()]
    assert labels == ["OpenAlex", "Deutsche Nationalbibliothek", "K10plus", "Crossref"]
    app.core.web.answer_with(lambda request: httpx2.Response(200, json={"message": {"DOI": "10.1000/x", "title": 1}}))
    assert ann.get(f"{route}/found", params={"database": "crossref"}).status_code == 502


def test_large_items_take_no_long_time(app: RunningApp, ann: TestClient) -> None:
    creators = [{"role": "author", "family": f"Name {number % 7}", "given": "A. - " * 20} for number in range(2000)]
    fields = {"title": "<i" * 50_000, "ISBN": "9 ," * 30_000, "DOI": "10.1000/first"}
    key = save(ann, kind="book", fields=fields, creators=creators)
    start = time.monotonic()
    compared(ann, key, CROSSREF)
    ask(ann, key, "records")
    assert time.monotonic() - start < 5


def link_many(app: RunningApp, client: TestClient, library: str, *keys: str) -> Json:
    response = client.post(f"{RECORDS}/libraries/{library}/searches", json={"items": list(keys)})
    assert response.status_code == 200, response.text
    for _ in range(400):
        job: Json = client.get(f"/api/v1/jobs/{response.json()['job']}").json()
        if job["status"] in ("done", "error", "cancelled"):
            break
        time.sleep(0.02)
    assert job["status"] == "done", job
    result: Json = job["result"]
    return result


@pytest.mark.parametrize("library", ["local", "remote"])
def test_link_many_items(app: RunningApp, ann: TestClient, library: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys.modules["bibliograph_plugins.records.many"], "PAUSE", 0.01)
    admin = app.login("admin")
    ticks = {"openalex": False, "library_catalogs-k10plus": False}
    body = {"databases": {"own": [], "enabled": ticks}}
    assert admin.put("/api/v1/plugins/access_admin/plugin-settings/records", json=body).status_code == 204
    assert [each["id"] for each in ann.get(f"{RECORDS}/ticked-databases").json()] == [
        "library_catalogs-dnb",
        "crossref",
    ]

    book = "<controlfield tag='001'>1</controlfield>" + field("100", _a="Hart, X.") + field("245", _a="Law")
    first, second = (
        book.replace(">1<", f">{number}<") + field("264", _c=year) for number, year in ((1, "1961"), (2, "1994"))
    )

    def respond(request: httpx2.Request) -> httpx2.Response:
        if request.url.host == "api.crossref.org":
            return httpx2.Response(500)
        asked = str(request.url.params.get("query"))
        return httpx2.Response(200, text=answer(first, second) if "Law" in asked else answer())

    app.core.web.answer_with(respond)
    hart = [{"role": "author", "family": "Hart", "given": "X."}]
    certain = save(ann, library, "book", fields={"title": "Law", "date": "1961"}, creators=hart)
    other = save(ann, library, "book", fields={"title": "Law", "date": "1970"}, creators=hart)
    missing = save(ann, library, "book", fields={"title": "Morality", "date": "1970"}, creators=hart)
    linked = save(ann, library, "book", fields={"title": "Law", "date": "1961"}, statements=[link(DNB)])
    unknown = save(ann, library, "book", fields={"title": "Law"})
    before = ann.get(f"{ITEMS}/{library}/items/{certain}").json()

    result = link_many(app, ann, library, certain, other, missing, linked, unknown)
    [problem] = result.pop("problems")
    assert "Crossref" in problem
    assert result == {"linked": 1, "suggested": [other], "missing": 1, "present": 1, "unsearchable": 1}
    after = ann.get(f"{ITEMS}/{library}/items/{certain}").json()
    assert [each["object"] for each in after["statements"]] == ["https://d-nb.info/1"]
    assert [after[name] for name in ("fields", "creators")] == [before[name] for name in ("fields", "creators")]
    assert not ann.get(f"{ITEMS}/{library}/items/{other}").json()["statements"]
    assert link_many(app, ann, library, certain)["present"] == 1


def test_who_can_link_many_items(app: RunningApp) -> None:
    bob = member(app, "bob", Right.VIEW)
    assert bob.post(f"{RECORDS}/libraries/local/searches", json={"items": ["A"]}).status_code == 403
