import httpx2
from bibliograph.config import ROOT
from bibliograph.testing import recorded_answers

from conftest import StartApp

ITEMS = "/api/v1/plugins/sources/sources/crossref/items"


def work(**more: object) -> dict[str, object]:
    return {"DOI": "10.1000/x", "type": "journal-article", "title": ["A title"], **more}


def test_convert_an_article(start_app: StartApp) -> None:
    app = start_app()
    app.core.web.answer_with(recorded_answers([ROOT / "plugins"]))
    page = app.add_user("ann").get(ITEMS, params={"text": "findings"}).json()
    assert page["total"] == 2
    article = page["items"][0]
    assert (article["title"], article["creators"], article["year"]) == ("The <i>first</i> finding", "Carberry", "2008")
    assert article["url"] == "https://doi.org/10.1000/first"
    item = article["item"]
    assert item["type"] == "journalArticle"
    assert item["fields"]["date"] == "2008-08-14"
    assert item["pids"] == {"publicationTitle": ["urn:issn:0378-5955"]}
    assert item["creators"][0]["pids"] == ["https://orcid.org/0000-0002-1825-0097"]
    chapter = page["items"][1]["item"]
    assert (chapter["type"], chapter["creators"][0]["family"]) == ("bookSection", "Institute of Findings")
    assert chapter["fields"]["publisher"] == "Findings Press"


def test_what_is_asked_for(start_app: StartApp) -> None:
    app = start_app()
    app.core.access.add_user("root", "correct horse", is_admin=True)
    requests: list[httpx2.Request] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        if request.url.path == "/works":
            return httpx2.Response(200, json={"message": {"total-results": 0, "items": []}})
        if "missing" in str(request.url):
            return httpx2.Response(404)
        return httpx2.Response(
            200, json={"message": work(subtitle=["More"], abstract="<jats:p>A &amp;amp; B</jats:p>")}
        )

    app.core.web.answer_with(answer)
    client = app.add_user("ann")

    def search(text: str) -> dict[str, object]:
        response = client.get(ITEMS, params={"text": text})
        assert response.status_code == 200, response.text
        found: dict[str, object] = response.json()
        return found

    assert search("https://doi.org/10.1000/missing")["total"] == 0
    [found] = client.get(ITEMS, params={"text": "doi:10.1000/x"}).json()["items"]
    assert requests[-1].url.raw_path == b"/works/10.1000%2Fx"
    assert found["title"] == "A title: More"
    assert found["item"]["fields"]["abstractNote"] == "A & B"
    search("978-3-16-148410-0")
    assert requests[-1].url.params["filter"] == "isbn:9783161484100"
    search("two  words")
    assert requests[-1].url.params["query.bibliographic"] == "two words"
    assert "mailto" not in requests[-1].url.params
