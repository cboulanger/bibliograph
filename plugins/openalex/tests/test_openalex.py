from typing import Any

import httpx2

from conftest import StartApp

ITEMS = "/api/v1/plugins/sources/sources/openalex/items"
WORK: dict[str, Any] = {
    "id": "https://openalex.org/W1",
    "type": "article",
    "doi": "https://doi.org/10.1000/x",
    "display_name": "A title",
    "publication_year": 2008,
    "publication_date": "2008-01-01",
    "language": None,
    "authorships": [
        {
            "raw_author_name": "Ludwig van Beethoven",
            "author": {"display_name": "L. Beethoven", "orcid": "https://orcid.org/0000-0002-1825-0097"},
        },
        {"raw_author_name": "", "author": {"display_name": "Plato", "orcid": None}},
    ],
    "primary_location": {
        "source": {
            "display_name": "Journal",
            "issn_l": "0378-5955",
            "type": "journal",
            "host_organization_name": "House",
        }
    },
    "biblio": {"volume": "7", "issue": None, "first_page": "1", "last_page": "3"},
    "abstract_inverted_index": {"words": [1, 3], "Many": [0], "are": [2]},
}


def test_search(start_app: StartApp) -> None:
    app = start_app()
    requests: list[httpx2.Request] = []
    works = [WORK]

    def answer(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, json={"meta": {"count": 30_000}, "results": works})

    app.core.web.answer_with(answer)
    client = app.add_user("ann")
    page = client.get(ITEMS, params={"text": "a title", "offset": 20, "limit": 20}).json()
    assert dict(requests[-1].url.params) == {"per_page": "20", "page": "2", "search": "a title"}
    # Only these can be looked at
    assert page["total"] == 10_000
    item = page["items"][0]["item"]
    assert item["type"] == "journalArticle"
    assert item["fields"] == {
        "title": "A title",
        "date": "2008",
        "volume": "7",
        "pages": "1–3",
        "DOI": "10.1000/x",
        "abstractNote": "Many words are words",
        "publicationTitle": "Journal",
        "ISSN": "0378-5955",
    }
    assert item["pids"] == {"publicationTitle": ["urn:issn:0378-5955"]}
    assert [(name["family"], name["given"], name["pids"]) for name in item["creators"]] == [
        ("van Beethoven", "Ludwig", ["https://orcid.org/0000-0002-1825-0097"]),
        ("Plato", None, []),
    ]

    client.get(ITEMS, params={"text": "10.1000/x"})
    assert requests[-1].url.params["filter"] == "doi:10.1000/x"
    count = len(requests)
    assert client.get(ITEMS, params={"text": "10.1000/x|10.1000/y"}).json()["total"] == 0
    assert len(requests) == count

    works[0] = {**WORK, "primary_location": {"source": {"display_name": "arXiv", "type": "repository"}}}
    [found] = client.get(ITEMS, params={"text": "x"}).json()["items"]
    assert (found["item"]["type"], found["item"]["fields"]["repository"]) == ("preprint", "arXiv")
