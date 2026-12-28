import time
from typing import Any

import httpx2
import pytest
from bibliograph.access import Right
from bibliograph.settings_store import SettingsStore
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient
from sru_marc.testing import answer, explanation, field, index, schema

from conftest import StartApp

SOURCES = "/api/v1/plugins/sources/sources"
SETTINGS = "/api/v1/plugins/access_admin/plugin-settings/library_catalogs"


BOOK = (
    "<leader>00000cam a2200000 c 4500</leader><controlfield tag='001'>123</controlfield>"
    + field("020", _a="9783161484100 (kart.)")
    + field("041", _a="ger")
    + field("100", _a="Goethe, Johann Wolfgang von", _0="(DE-588)118540238", _4="aut")
    + field("245", _a="\x98Die\x9c Leiden /".replace("\x98", "&#152;").replace("\x9c", "&#156;"), _b="ein Roman /")
    + field("250", _a="2. Aufl.")
    + field("264", "1", _a="Berlin :", _b="Verlag,", _c="[1999]")
    + field("300", _a="XII, 321 S.")
    + field("490", _a="Reihe ;", _v="7")
    + field("650", _a="Liebe")
    + field("700", _a="Muster, Eva", _e="Hrsg.")
    + field("700", _a="Prüfer, Pia", _4="dgs")
    + field("710", _a="Institut", _b="Abteilung", _4="isb")
)
ARTICLE = (
    "<leader>00000naa a2200000 c 4500</leader><controlfield tag='001'>456</controlfield>"
    + field("100", _a="Plato")
    + field("245", _a="Aufsatz")
    + field("264", "1", _c="2001")
    + field("773", _t="Zeitschrift", _x="0378-5955", _g="volume:7", _g2="number:2", _g3="pages:1-9")
)
THESIS = field("245", _a="Arbeit") + field("502", _b="Dissertation", _c="Universität Bonn", _d="2005")


def items(start_app: StartApp, *records: str) -> list[dict[str, Any]]:
    app = start_app()
    app.core.web.answer_with(lambda request: httpx2.Response(200, text=answer(*records)))
    page = app.add_user("ann").get(f"{SOURCES}/library_catalogs-k10plus/items", params={"text": "x"}).json()
    return [found["item"] for found in page["items"]]


def test_convert(start_app: StartApp) -> None:
    book, article, thesis = items(start_app, BOOK, ARTICLE, THESIS)
    assert book["type"] == "book"
    assert book["fields"] == {
        "title": "Die Leiden: ein Roman",
        "date": "1999",
        "place": "Berlin",
        "publisher": "Verlag",
        "edition": "2. Aufl",
        "ISBN": "9783161484100",
        "language": "ger",
        "libraryCatalog": "K10plus",
        "numPages": "321",
        "series": "Reihe",
        "seriesNumber": "7",
    }
    assert [(name["role"], name["family"], name["pids"]) for name in book["creators"]] == [
        ("author", "Goethe", ["https://d-nb.info/gnd/118540238"]),
        ("editor", "Muster", []),
    ]
    assert book["tags"] == ["Liebe"]
    assert article["type"] == "journalArticle"
    assert article["pids"] == {"publicationTitle": ["urn:issn:0378-5955"]}
    parts = ("publicationTitle", "volume", "issue", "pages", "date")
    assert [article["fields"][name] for name in parts] == ["Zeitschrift", "7", "2", "1-9", "2001"]
    assert (thesis["type"], thesis["fields"]["university"], thesis["fields"]["date"]) == (
        "thesis",
        "Universität Bonn",
        "2005",
    )


def test_queries_cannot_be_changed_by_the_text(start_app: StartApp) -> None:
    app = start_app()
    requests: list[httpx2.Request] = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, text=answer())

    app.core.web.answer_with(respond)
    client = app.add_user("ann")
    for text, query in (
        ('goethe" or pica.all="*  -', 'pica.all="goethe" and pica.all="or" and pica.all="pica.all="'),
        ("978-3-16-148410-0", 'pica.isb="9783161484100"'),
    ):
        client.get(f"{SOURCES}/library_catalogs-k10plus/items", params={"text": text, "offset": 20})
        assert requests[-1].url.params["query"] == query
        assert requests[-1].url.params["startRecord"] == "21"
    count = len(requests)
    assert client.get(f"{SOURCES}/library_catalogs-k10plus/items", params={"text": '"*'}).json()["total"] == 0
    assert len(requests) == count


def test_answers_that_cannot_be_read(start_app: StartApp) -> None:
    app = start_app()
    client = app.add_user("ann")
    problem = (
        '<r><diagnostics><diagnostic xmlns="x"><message>Unsupported index</message></diagnostic></diagnostics></r>'
    )
    texts = ["no xml", "<a/>", problem]
    app.core.web.answer_with(lambda request: httpx2.Response(200, text=texts.pop(0)))
    while texts:
        response = client.get(f"{SOURCES}/library_catalogs-k10plus/items", params={"text": "x"})
        assert response.status_code == 502
    assert "Unsupported index" in response.text


MINE = {
    "name": "Mine",
    "address": "https://example.org/sru",
    "schema": "marcxml",
    "words": 'any="{word}"',
    "isbn": "",
    "page": "",
}


def labels(client: TestClient) -> list[str]:
    return [source["label"] for source in client.get(SOURCES).json()]


@pytest.mark.parametrize(
    ("printed", "date"),
    [("c1991.", "1991"), ("[1999]", "1999"), ("©2004", "2004"), ("1961.", "1961"), ("ca. 1900", "ca. 1900")],
)
def test_dates(start_app: StartApp, printed: str, date: str) -> None:
    [item] = items(start_app, field("245", _a="Titel") + field("260", _c=printed))
    assert item["fields"]["date"] == date


def test_own_catalogs(start_app: StartApp) -> None:
    app = start_app()
    admin = app.login("admin")
    ann = app.add_user("ann", "books", Right.EDIT)
    assert {"K10plus", "Deutsche Nationalbibliothek"} <= set(labels(ann))
    own = {"id": "mine", "values": MINE}
    changed = {"own": [own], "enabled": {"k10plus": False}}
    assert admin.put(SETTINGS, json={"catalogs": changed}).status_code < 300
    assert "Mine" in labels(ann) and "K10plus" not in labels(ann)
    assert admin.put(SETTINGS, json={"catalogs": {"own": [own], "enabled": {"mine": False}}}).status_code < 300
    assert "Mine" not in labels(ann)
    for wrong in (
        {"address": "ftp://example.org"},
        {"words": "any=x"},
        {"isbn": "isbn=x"},
        {"page": "https://example.org"},
        {"page": "javascript:{id}"},
        {"schema": ""},
    ):
        value = {"own": [{"id": "mine", "values": MINE | wrong}]}
        assert admin.put(SETTINGS, json={"catalogs": value}).status_code == 400, wrong


def test_national_libraries(start_app: StartApp) -> None:
    app = start_app()
    admin = app.login("admin")
    ann = app.add_user("ann", "books", Right.EDIT)
    names = {"Library of Congress", "British Library"}
    assert not names & set(labels(ann)), "An administrator switches them on"
    settings = {"catalogs": {"enabled": {"loc": True, "bl": True}}}
    assert admin.put(SETTINGS, json=settings).status_code < 300
    assert names <= set(labels(ann))
    requests: list[httpx2.Request] = []
    title = field("245", _a="Titel")
    records = [
        "<controlfield tag='001'>990011</controlfield>" + field("010", _a="agr 25000003 ") + title,
        "<controlfield tag='001'>990022</controlfield>" + title,
    ]

    def respond(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, text=answer(*records))

    app.core.web.answer_with(respond)

    def search(catalog: str, text: str) -> tuple[str, list[str]]:
        page = ann.get(f"{SOURCES}/library_catalogs-{catalog}/items", params={"text": text}).json()
        return requests[-1].url.params["query"], [found["url"] for found in page["items"]]

    # The Library of Congress finds nothing for words with accents, and its pages have a number of their own
    assert search("loc", "Größe é") == (
        'cql.anywhere="Grosse" and cql.anywhere="e"',
        ["https://lccn.loc.gov/agr25000003", ""],
    )
    query, urls = search("bl", "Größe")
    assert query == 'alma.all_for_ui="Größe"'
    assert [url.rpartition("=")[2] for url in urls] == ["alma990011", "alma990022"]


def test_convert_the_text_of_the_first_version(start_app: StartApp) -> None:
    text = """
K10plus | https://sru.k10plus.de/opac-de-627 | marcxml | pica.all="{word}" | pica.isb="{isbn}" | https://opac.k10plus.de/DB=2.299/PPNSET?PPN={id}
Mine | https://example.org/sru | marcxml | any="{word}"
Not complete | https://example.org"""
    app = start_app()
    admin = app.login("admin")
    SettingsStore(app.core.database, "library_catalogs").set("catalogs", text)
    for enabled in (False, True):
        response = admin.put("/api/v1/plugins/library_catalogs", json={"enabled": enabled})
        assert response.status_code < 300, response.text
    settings = admin.get("/api/v1/plugins/access_admin/plugin-settings").json()
    values = next(each["values"] for each in settings if each["plugin"] == "library_catalogs")
    # The German National Library was removed by the administrator
    assert values["catalogs"] == {
        "own": [{"id": "own-1", "values": dict(list(MINE.items())[:4]), "enabled": True}],
        "enabled": {"k10plus": True, "dnb": False},
    }


def look_up(app: RunningApp, content: str | int, address: str = MINE["address"]) -> dict[str, Any]:
    """What the server finds out if the catalogue answers with a text, or with a status."""
    requests: list[httpx2.Request] = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(content) if isinstance(content, int) else httpx2.Response(200, text=content)

    app.core.web.answer_with(respond)
    response = app.login("admin").post(f"{SETTINGS}/catalogs/look-up", json={"values": {"address": address}})
    assert response.status_code == 200, response.text
    assert str(requests[0].url) == "https://example.org/sru?version=1.1&operation=explain"
    found: dict[str, Any] = response.json()
    assert found["values"]["address"] == "https://example.org/sru"
    return found


def test_look_up(start_app: StartApp) -> None:
    indexes = index("x.title", "Title") + index("x.isbn") + index("x.woe", "All")
    indexes += (
        '<index><title>Words</title><map><name set="x">w</name></map><map><name set="cql">anywhere</name></map></index>'
    )
    schemas = schema("MARC21plus-xml") + schema("MARC21-xml") + schema("dc", "info:srw/schema/1/dc-v1.1")
    app = start_app()
    found = look_up(app, explanation("Music <b/>", indexes, schemas), " https://example.org/sru?version=1.1#x ")
    assert found["values"] == {
        "address": "https://example.org/sru",
        "name": "Music",
        "schema": "MARC21-xml",
        "words": 'x.w="{word}"',
        "isbn": 'x.isbn="{isbn}"',
        "record": "",
        "title": 'x.title="{word}"',
        "author": "",
    }
    assert found["is_complete"] and found["is_usable"]
    assert [each["note"] for each in found["options"]["words"]] == ["x.w", "x.woe", "x.title", "x.isbn"]
    assert found["options"]["isbn"][0] == {"value": 'x.isbn="{isbn}"', "label": "x.isbn", "note": "x.isbn"}
    assert [each["value"] for each in found["options"]["schema"]] == ["MARC21-xml", "MARC21plus-xml"]


def test_look_up_with_alma(start_app: StartApp) -> None:
    """Its servers have no name, and an index of their own for all words."""
    indexes = index("alma.all_for_ui", "Keywords") + index("alma.isbn", "ISBN " + "x" * 600)
    schemas = schema("marcxml", "http://www.loc.gov/standards/marcxml/schema/MARC21slim.xsd")
    found = look_up(start_app(), explanation("", indexes, schemas))
    assert (found["values"]["name"], found["values"]["words"]) == ("", 'alma.all_for_ui="{word}"')
    assert found["is_usable"] and not found["is_complete"]
    assert len(found["options"]["isbn"][0]["label"]) == 100


@pytest.mark.parametrize(
    ("content", "is_usable", "message"),
    [
        (explanation("Mine", index("dc.any"), schema("dc", "x", "Dublin Core")), False, "only Dublin Core"),
        ("<!DOCTYPE html><p>Search<br>", False, "no SRU server"),
        (404, False, "no SRU server"),
        (answer(), True, "does not describe itself"),
        (explanation("Mine"), True, "Mine answers. It does not tell everything"),
        (500, True, "error 500"),
    ],
)
def test_look_up_without_success(start_app: StartApp, content: str | int, is_usable: bool, message: str) -> None:
    found = look_up(start_app(), content)
    assert (found["is_usable"], found["is_complete"]) == (is_usable, False)
    assert message in found["message"]["en"]


def test_only_administrators_get_help_with_entries(start_app: StartApp) -> None:
    app = start_app()
    ann = app.add_user("ann")
    for route, body in (("look-up", {"values": MINE}), ("try", {"values": MINE, "text": "x"})):
        assert ann.post(f"{SETTINGS}/catalogs/{route}", json=body).status_code == 403
        assert app.login("admin").post(f"{SETTINGS}/unknown/{route}", json=body).status_code == 404
    wrong = {"values": {"address": "file:///etc/passwd"}}
    assert app.login("admin").post(f"{SETTINGS}/catalogs/look-up", json=wrong).status_code == 400


def test_try(start_app: StartApp) -> None:
    app = start_app()
    admin = app.login("admin")

    def attempt(content: str, text: str = "x", **values: str) -> dict[str, Any]:
        app.core.web.answer_with(lambda request: httpx2.Response(200, text=content))
        response = admin.post(f"{SETTINGS}/catalogs/try", json={"values": MINE | values, "text": text})
        result: dict[str, Any] = response.json()
        return result

    book = BOOK.replace(">123<", ">123456<")
    found = attempt(answer(book, ARTICLE, total=1550))
    assert (found["total"], found["problem"]) == (1550, {})
    assert found["results"] == [
        {"title": "Die Leiden: ein Roman", "note": "Goethe, Johann Wolfgang von · 1999"},
        {"title": "Aufsatz", "note": "Plato · 2001"},
    ]
    # The number 456 is too short to look for it in an address
    assert found["placeholders"] == {"page": {"123456": "{id}"}}
    assert attempt(answer())["total"] == 0

    def problem(content: str, text: str = "x", **values: str) -> tuple[str, str]:
        result = attempt(content, text, **values)
        return result["field"], result["problem"]["en"]

    refusal = "<r><diagnostic><details>{}</details><message>XYZ</message></diagnostic></r>"
    unknown = refusal.format("Unsupported index")
    assert problem(unknown) == ("words", "The search is refused. Unsupported index: XYZ")
    assert problem(unknown, "9783161484100", isbn='b="{isbn}"')[0] == "isbn"
    assert problem(refusal.format("Unknown schema for retrieval"))[0] == "schema"
    assert problem(answer(field("999", _a="x")))[0] == "schema"
    assert problem(answer(), words="any")[0] == "words"


def test_large_records_take_no_long_time(start_app: StartApp) -> None:
    start = time.monotonic()
    items(start_app, field("245", _a="/ :" * 200_000) + field("700", _a="a, " * 200_000) * 5)
    assert time.monotonic() - start < 10
