from collections.abc import Sequence
from typing import Any

import httpx2
import pytest
from bibliograph.citation_api import Citation, CitationSource, CitationSources, Direction, Work
from bibliograph.errors import ServiceUnavailable
from bibliograph.testing import RunningApp

from conftest import StartApp

PAGE = "https://openalex.org/"


def work(number: int, doi: str = "", cites: Sequence[int] = (), cited_by: int = 0, **others: object) -> dict[str, Any]:
    name = f"{PAGE}W{number}"
    ids = {"openalex": name, "doi": f"https://doi.org/{doi}"} if doi else {"openalex": name}
    references = [f"{PAGE}W{each}" for each in cites]
    return {"id": name, "ids": ids, "referenced_works": references, "cited_by_count": cited_by, **others}


WORKS = [
    work(1, "10.5555/Citing", cites=[2, 3], cited_by=2),
    work(2, "10.5555/cited", cited_by=1),
    work(
        3,
        display_name="A Book Elsewhere",
        publication_year=1922,
        authorships=[{"raw_author_name": "Max Weber"}, {"author": {"display_name": "Plato"}}],
    ),
    work(4, "10.5555/later", cites=[1]),
    work(5, cites=[1, 9]),
    work(6, "10.5555/popular", cites=[2], cited_by=5001),
]


class Service:
    """Answers like OpenAlex."""

    def __init__(self) -> None:
        self.requests: list[httpx2.Request] = []
        self.silent = ""
        """The condition for which there is no answer"""

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        condition, _, text = request.url.params["filter"].partition(":")
        if condition == self.silent:
            raise httpx2.ReadTimeout("slow")
        values = {each.lower() for each in text.split("|")}
        found = [each for each in WORKS if values & self._values(each, condition)]
        size = int(request.url.params["per_page"])
        start = (int(request.url.params["page"]) - 1) * size
        return httpx2.Response(200, json={"meta": {"count": len(found)}, "results": found[start : start + size]})

    @staticmethod
    def _values(found: dict[str, Any], condition: str) -> set[str]:
        if condition == "cites":
            return {each.removeprefix(PAGE).lower() for each in found["referenced_works"]}
        return {found["ids"].get(condition, "").removeprefix(PAGE).removeprefix("https://doi.org/").lower()}


@pytest.fixture
def service() -> Service:
    return Service()


@pytest.fixture
def source(start_app: StartApp, service: Service) -> CitationSource:
    app: RunningApp = start_app()
    app.core.web.answer_with(service)
    services = app.core.services.all(CitationSources)
    [found] = [each for _, plugin in services for each in plugin.citation_sources() if each.id == "openalex"]
    return found


def pairs(citations: Sequence[Citation], direction: Direction) -> list[tuple[int, list[str], str]]:
    return [(each.asked, each.other.ids, each.source) for each in citations if each.direction is direction]


def test_find_and_describe(source: CitationSource) -> None:
    found = source.find([["isbn:9783161484100"], ["doi:10.5555/citing"], ["doi:10.5555/unknown"], ["openalex:W2"]])
    # The evidence is always the work that cites
    assert pairs(found.citations, Direction.CITES) == [
        (1, ["doi:10.5555/cited", "openalex:W2"], f"{PAGE}W1"),
        (1, ["openalex:W3"], f"{PAGE}W1"),
    ]
    assert pairs(found.citations, Direction.CITED_BY) == [
        (3, ["doi:10.5555/citing", "openalex:W1"], f"{PAGE}W1"),
        (1, ["doi:10.5555/later", "openalex:W4"], f"{PAGE}W4"),
        (1, ["openalex:W5"], f"{PAGE}W5"),
        (3, ["doi:10.5555/popular", "openalex:W6"], f"{PAGE}W6"),
    ]
    assert found.problems == []

    [book, unknown] = source.describe([Work(ids=["openalex:W3"]), Work(ids=["openalex:W99"])])
    assert (book.title, book.creators, book.year) == ("A Book Elsewhere", "Weber, Plato", "1922")
    assert unknown.title == ""


def test_pages(source: CitationSource, service: Service, monkeypatch: pytest.MonkeyPatch) -> None:
    citing = [work(number, cites=[1000, 1001]) for number in range(1, 151)]
    many = [work(1000, "10.5555/x", cited_by=5000), work(1001, "10.5555/y", cited_by=5000)]
    monkeypatch.setitem(globals(), "WORKS", [*citing, *many])
    found = source.find([["doi:10.5555/x"], ["doi:10.5555/y"]])
    assert len(found.citations) == 300
    # Two publications with so many citations are asked for one after the other
    asked = [(request.url.params["filter"], request.url.params["page"]) for request in service.requests[1:]]
    assert asked == [("cites:W1000", "1"), ("cites:W1000", "2"), ("cites:W1001", "1"), ("cites:W1001", "2")]


def test_popular_publications_and_missing_answers(source: CitationSource, service: Service) -> None:
    found = source.find([["doi:10.5555/popular"]])
    assert found.problems == ["10.5555/popular: 5001 publications cite it, which are too many to compare"]
    assert [each.other.ids[-1] for each in found.citations] == ["openalex:W2"]

    service.silent = "cites"
    found = source.find([["doi:10.5555/citing"]])
    assert len(found.citations) == 2
    assert found.problems == ["Some publications that cite are missing: OpenAlex does not answer"]
    service.silent = "doi"
    with pytest.raises(ServiceUnavailable):
        source.find([["doi:10.5555/citing"]])


def test_identifiers_cannot_change_the_condition(source: CitationSource, service: Service) -> None:
    assert source.find([["doi:10.5555/a,type:book"], ["doi:10.5555/a|10.5555/cited"]]).citations == []
    assert service.requests == []


def test_many_values_are_divided(source: CitationSource, service: Service) -> None:
    source.describe([Work(ids=[f"openalex:W{number}"]) for number in range(100, 250)])
    assert [request.url.params["filter"].count("W") for request in service.requests] == [100, 50]
