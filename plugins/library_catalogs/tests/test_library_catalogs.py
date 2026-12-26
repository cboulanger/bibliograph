import time
from typing import Any

import httpx2
from bibliograph.access import Right

from conftest import StartApp

SOURCES = "/api/v1/plugins/sources/sources"
SETTINGS = "/api/v1/plugins/access_admin/plugin-settings/library_catalogs"


def answer(*records: str, total: int | None = None) -> str:
    data = "".join(
        f'<recordData><record xmlns="http://www.loc.gov/MARC21/slim">{record}</record></recordData>'
        for record in records
    )
    count = len(records) if total is None else total
    return f'<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/"><numberOfRecords>{count}</numberOfRecords><records>{data}</records></searchRetrieveResponse>'


def field(tag: str, second: str = " ", **parts: str) -> str:
    """Names of parts start with an underscore, and can have a number to occur several times."""
    inner = "".join(f'<subfield code="{name[1]}">{text}</subfield>' for name, text in parts.items())
    return f'<datafield tag="{tag}" ind1="1" ind2="{second}">{inner}</datafield>'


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
    page = app.add_user("ann").get(f"{SOURCES}/library_catalogs-0/items", params={"text": "x"}).json()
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
        client.get(f"{SOURCES}/library_catalogs-0/items", params={"text": text, "offset": 20})
        assert requests[-1].url.params["query"] == query
        assert requests[-1].url.params["startRecord"] == "21"
    count = len(requests)
    assert client.get(f"{SOURCES}/library_catalogs-0/items", params={"text": '"*'}).json()["total"] == 0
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
        response = client.get(f"{SOURCES}/library_catalogs-0/items", params={"text": "x"})
        assert response.status_code == 502
    assert "Unsupported index" in response.text


def test_own_catalogs(start_app: StartApp) -> None:
    app = start_app()
    admin = app.login("admin")
    text = 'Mine | https://example.org/sru | marcxml | any="{word}"'
    assert admin.put(SETTINGS, json={"catalogs": text}).status_code < 300
    labels = [source["label"] for source in app.add_user("ann", "books", Right.EDIT).get(SOURCES).json()]
    assert "Mine" in labels and "K10plus" not in labels
    assert admin.put(SETTINGS, json={"catalogs": "Mine | https://example.org"}).status_code == 400


def test_large_records_take_no_long_time(start_app: StartApp) -> None:
    start = time.monotonic()
    items(start_app, field("245", _a="/ :" * 200_000) + field("700", _a="a, " * 200_000) * 5)
    assert time.monotonic() - start < 10
