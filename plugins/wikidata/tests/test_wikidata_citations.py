"""The queries are answered by a real SPARQL engine, with two graphs as in Wikidata."""

from collections.abc import Sequence
from urllib.parse import parse_qs

import httpx2
import pytest
from bibliograph.citation_api import Citation, CitationSource, CitationSources, Direction
from bibliograph.testing import RunningApp
from pyoxigraph import QueryResultsFormat, QuerySolutions, RdfFormat, Store

from conftest import StartApp

PREFIXES = """@prefix wd: <http://www.wikidata.org/entity/> . @prefix wdt: <http://www.wikidata.org/prop/direct/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> . @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
"""
ARTICLES = """
wd:Q1 wdt:P356 "10.5555/CITING" ; wdt:P2860 wd:Q2, wd:Q3, wd:Q4 .
wd:Q2 wdt:P356 "10.5555/CITED" ; wdt:P698 "77" ; wdt:P1476 "A printed title"@fr ; rdfs:label "A label"@en ;
  wdt:P577 "2019-04-01T00:00:00Z"^^xsd:dateTime .
wd:Q5 wdt:P356 "10.5555/LATER" ; wdt:P2860 wd:Q1 .
"""
OTHERS = """
wd:Q3 wdt:P212 "978-3-16-148410-0" ; rdfs:label "Ein Buch"@de, "A book"@en .
wd:Q6 wdt:P356 "10.5555/BOOK" ; wdt:P2860 wd:Q2 .
"""


class QueryService:
    """Answers like the query service of Wikidata."""

    def __init__(self) -> None:
        self.graphs: dict[str, Store] = {}
        for host, text in (("query-scholarly-next", ARTICLES), ("query-next", OTHERS)):
            store = Store()
            store.load(PREFIXES + text, format=RdfFormat.TURTLE)
            self.graphs[f"{host}.wikidata.org"] = store
        self.queries: list[str] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        [query] = parse_qs(request.read().decode())["query"]
        self.queries.append(query)
        found = self.graphs[request.url.host].query(query)
        assert isinstance(found, QuerySolutions)
        return httpx2.Response(200, content=found.serialize(format=QueryResultsFormat.JSON))


@pytest.fixture
def service() -> QueryService:
    return QueryService()


@pytest.fixture
def source(start_app: StartApp, service: QueryService) -> CitationSource:
    app: RunningApp = start_app()
    app.core.web.answer_with(service)
    services = app.core.services.all(CitationSources)
    [source] = [each for _, plugin in services for each in plugin.citation_sources() if each.id == "wikidata"]
    return source


def ids(citations: Sequence[Citation], direction: Direction) -> list[tuple[int, list[str]]]:
    return sorted((each.asked, each.other.ids) for each in citations if each.direction is direction)


def test_find_in_both_graphs(source: CitationSource) -> None:
    found = source.find([["doi:10.5555/citing"], ["doi:10.5555/unknown"], ["pmid:77"]])
    assert ids(found.citations, Direction.CITES) == [
        (0, ["doi:10.5555/cited", "pmid:77", "wikidata:Q2"]),
        (0, ["isbn:9783161484100", "wikidata:Q3"]),
        (0, ["wikidata:Q4"]),
    ]
    assert ids(found.citations, Direction.CITED_BY) == [
        (0, ["doi:10.5555/later", "wikidata:Q5"]),
        (2, ["doi:10.5555/book", "wikidata:Q6"]),
        (2, ["doi:10.5555/citing", "wikidata:Q1"]),
    ]
    # The property is part of the item that cites
    assert {each.source for each in found.citations if each.asked == 2} == {
        "http://www.wikidata.org/entity/Q1",
        "http://www.wikidata.org/entity/Q6",
    }


def test_describe(source: CitationSource) -> None:
    found = source.find([["wikidata:Q1"]])
    works = sorted(
        (each.other for each in found.citations if each.direction is Direction.CITES), key=lambda w: w.ids[-1]
    )
    described = [(work.title, work.year) for work in source.describe(works)]
    assert described == [("A printed title", "2019"), ("A book", ""), ("", "")]


def test_nothing_is_asked_without_an_identifier(source: CitationSource, service: QueryService) -> None:
    assert source.find([["isbn:9783161484100"]]).citations == []
    assert service.queries == []


def test_a_doi_cannot_change_the_query(source: CitationSource) -> None:
    assert source.find([['doi:10.5555/x"}}union{?item?p?citing}#\\']]).citations == []
