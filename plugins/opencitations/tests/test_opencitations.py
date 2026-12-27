import json
from collections.abc import Sequence
from pathlib import Path

import httpx2
import pytest
from bibliograph.citation_api import Citation, CitationSource, CitationSources, Direction, Work
from bibliograph.errors import ServiceUnavailable
from bibliograph.testing import RunningApp

from conftest import StartApp

ANSWERS = json.loads((Path(__file__).parent / "web.json").read_text(encoding="utf-8"))


def source_of(app: RunningApp) -> CitationSource:
    services = app.core.services.all(CitationSources)
    [source] = [each for _, service in services for each in service.citation_sources() if each.id == "opencitations"]
    return source


def ids(citations: Sequence[Citation], direction: Direction) -> list[tuple[int, list[str]]]:
    return [(each.asked, each.other.ids) for each in citations if each.direction is direction]


def test_find_and_describe(start_app: StartApp) -> None:
    source = source_of(start_app())
    found = source.find([["isbn:9783161484100"], ["doi:10.5555/citing", "pmid:1"], ["doi:10.5555/unknown"]])
    # One of the publications has no identifier that others know
    expected = [(1, ["doi:10.5555/cited"]), (1, ["doi:10.5555/elsewhere", "pmid:77"])]
    assert ids(found.citations, Direction.CITES) == expected
    assert ids(found.citations, Direction.CITED_BY) == [(1, ["doi:10.5555/later"])]
    assert found.citations[0].source == "https://w3id.org/oc/index/ci/0611-0612"
    assert found.problems == []

    [work] = source.describe([found.citations[1].other])
    [unknown] = source.describe([Work(ids=["doi:10.5555/unknown"])])
    assert (work.title, work.creators, work.year) == (
        "A Publication Elsewhere",
        "Carberry, Institute Of Findings",
        "2019",
    )
    assert unknown.title == ""


def test_one_publication_does_not_stop_the_others(start_app: StartApp, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("time.sleep", lambda _: None)
    app = start_app()
    source = source_of(app)
    requests: list[httpx2.Request] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        address = str(request.url)
        if address.endswith("citation-count/doi:10.5555/popular"):
            return httpx2.Response(200, json=[{"count": "11679"}])
        if address.endswith("slow"):
            raise httpx2.ReadTimeout("slow")
        return httpx2.Response(200, json=ANSWERS.get(address, []))

    app.core.web.answer_with(answer)
    found = source.find([["doi:10.5555/popular"], ["doi:10.5555/slow"], ["doi:10.5555/citing"]])
    assert len(found.citations) == 3
    assert found.problems == [
        "10.5555/popular: 11679 publications cite it, which are too many to compare",
        "10.5555/slow: OpenCitations does not answer",
        "10.5555/slow: OpenCitations does not answer",
    ]
    assert not any("citations/doi:10.5555/popular" in str(request.url) for request in requests)
    with pytest.raises(ServiceUnavailable):
        source.find([["doi:10.5555/slow"]])


def test_token_and_strange_identifiers(start_app: StartApp) -> None:
    app = start_app()
    requests: list[httpx2.Request] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, json=[])

    app.core.web.answer_with(answer)
    source_of(app).find([["doi:10.5555/a?b#c"]])
    assert all(request.url.raw_path.endswith(b"doi:10.5555/a%3Fb%23c") for request in requests)
    assert "Authorization" not in requests[0].headers
