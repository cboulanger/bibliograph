"""Asks Wikidata which publications cite each other, with its query service (SPARQL).

Wikidata is divided there: scholarly articles are in one graph, and everything else, also books, is in another one. Both are
asked. See https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service/WDQS_graph_split.
"""

from collections.abc import Callable, Iterable, Sequence
from itertools import batched

from bibliograph.plugin_api import (
    Answer,
    Citation,
    CitationSource,
    Direction,
    FoundCitations,
    WebService,
    Work,
    WorkId,
    work_id,
    work_ids,
)

ENTITY = "http://www.wikidata.org/entity/"
PREFIX = f"PREFIX wd: <{ENTITY}> "
"""Short addresses, because the query service refuses long queries"""
PROPERTY = "http://www.wikidata.org/prop/direct/"
CITES = "P2860"
TITLE = "P1476"
PUBLISHED = "P577"
LABEL = "http://www.w3.org/2000/01/rdf-schema#label"
IDENTIFIERS = {
    "P356": WorkId.DOI,
    "P698": WorkId.PMID,
    "P212": WorkId.ISBN,
    "P957": WorkId.ISBN,
}
"""Properties with identifiers of publications"""
ASKED = {WorkId.DOI: "P356", WorkId.PMID: "P698"}
"""Those by which publications are found. ISBNs have hyphens in Wikidata, whose places we do not know"""
MAX_LINKS = 20_000
"""Citations in one answer"""
MAX_VALUES = 2000
"""Items in one query"""


class _Term(Answer):
    value: str = ""


class _Results(Answer):
    bindings: list[dict[str, _Term]] = []


class _Answer(Answer):
    results: _Results


class WikidataCitations(CitationSource):
    """The property "cites work" of Wikidata."""

    id = "wikidata"
    label = "Wikidata"
    batch_size = 100

    def __init__(self, graphs: Sequence[WebService], language: Callable[[], str]):
        """
        Args:
            graphs: The query services
            language: Returns the code of the language in which names are wanted
        """
        self._graphs = graphs
        self._language = language

    def find(self, works: Sequence[Sequence[str]]) -> FoundCitations:
        """All publications are asked for together: which items they are, their citations, and who the others are."""
        asked = self._resolve(works)
        if not asked:
            return FoundCitations(citations=[])
        items = _values("?item", asked)
        links = self._ask(
            f"SELECT DISTINCT ?citing ?cited WHERE {{ {{ {items} ?item <{PROPERTY}{CITES}> ?cited . BIND(?item AS ?citing) }} UNION {{ {items} ?citing <{PROPERTY}{CITES}> ?item . BIND(?item AS ?cited) }} }} LIMIT {MAX_LINKS}"
        )
        pairs = dict.fromkeys((_number(each["citing"]), _number(each["cited"])) for each in links)
        ids = self._identify({number for pair in pairs for number in pair})
        found = FoundCitations(citations=[])
        for citing, cited in pairs:
            for own, other, direction in ((citing, cited, Direction.CITES), (cited, citing, Direction.CITED_BY)):
                found.citations += [
                    Citation(asked=place, direction=direction, other=Work(ids=ids[other]), source=ENTITY + citing)
                    for place in asked.get(own, ())
                ]
        if len(links) >= MAX_LINKS:
            found.problems.append(
                "Wikidata knows too many citations for one answer. Please ask for fewer items at once"
            )
        return found

    def describe(self, works: Sequence[Work]) -> list[Work]:
        """The title and the year."""
        numbers = [_wikidata(work.ids) for work in works]
        titles: dict[str, str] = {}
        years: dict[str, str] = {}
        languages = f'"{self._language()}", "mul", "en"'
        for batch in batched([number for number in numbers if number], MAX_VALUES, strict=False):
            items = _values("?item", batch)
            rows = self._ask(
                f"SELECT ?item ?title ?label ?date WHERE {{ {items} {{ {{ ?item <{PROPERTY}{TITLE}> ?title }} UNION {{ ?item <{LABEL}> ?label FILTER(LANG(?label) IN ({languages})) }} UNION {{ ?item <{PROPERTY}{PUBLISHED}> ?date }} }} }}"
            )
            for row in rows:
                number = _number(row["item"])
                if "date" in row:
                    years.setdefault(number, row["date"].value[:4])
                elif "title" in row:
                    # The printed title counts more than the name of the item
                    titles[number] = row["title"].value
                elif "label" in row:
                    titles.setdefault(number, row["label"].value)
        return [
            work.model_copy(update={"title": titles.get(number, ""), "year": years.get(number, "")})
            for work, number in zip(works, numbers, strict=True)
        ]

    def _resolve(self, works: Sequence[Sequence[str]]) -> dict[str, list[int]]:
        """The numbers of the items, with the places of the publications in the list."""
        places: dict[str, list[int]] = {}
        for place, identifiers in enumerate(works):
            for each in identifiers:
                places.setdefault(each, []).append(place)
        parts = []
        for kind, name in ASKED.items():
            # Wikidata writes DOIs in upper case
            texts = [each.partition(":")[2].upper() for each in places if each.startswith(f"{kind}:")]
            if texts:
                values = " ".join(_quoted(text) for text in texts)
                parts.append(f"{{ VALUES ?{kind} {{ {values} }} ?item <{PROPERTY}{name}> ?{kind} }}")
        found: dict[str, list[int]] = {}
        for each, own in places.items():
            if each.startswith(f"{WorkId.WIKIDATA}:"):
                found.setdefault(each.partition(":")[2], []).extend(own)
        for row in self._ask(f"SELECT * WHERE {{ {' UNION '.join(parts)} }}") if parts else ():
            for kind in ASKED:
                identifier = work_id(kind, row[kind].value) if kind in row else None
                found.setdefault(_number(row["item"]), []).extend(places.get(identifier or "", ()))
        return {number: sorted(set(own)) for number, own in found.items() if own}

    def _identify(self, numbers: Iterable[str]) -> dict[str, list[str]]:
        """All identifiers of items."""
        found: dict[str, list[str]] = {number: [f"{WorkId.WIKIDATA}:{number}"] for number in numbers}
        for batch in batched(sorted(found), MAX_VALUES, strict=False):
            items = _values("?item", batch)
            parts = [f"{{ ?item <{PROPERTY}{name}> ?{name} }}" for name in IDENTIFIERS]
            for row in self._ask(f"SELECT * WHERE {{ {items} {{ {' UNION '.join(parts)} }} }}"):
                for name, kind in IDENTIFIERS.items():
                    if name in row and (identifier := work_id(kind, row[name].value)):
                        found[_number(row["item"])].append(identifier)
        return {number: work_ids(identifiers) for number, identifiers in found.items()}

    def _ask(self, query: str) -> list[dict[str, _Term]]:
        """The answers of all graphs together. A form can be longer than an address."""
        return [
            row
            for graph in self._graphs
            for row in graph.post(_Answer, "/sparql", {"query": PREFIX + query}).results.bindings
        ]


def _number(term: _Term) -> str:
    return term.value.removeprefix(ENTITY)


def _wikidata(identifiers: Iterable[str]) -> str:
    prefix = f"{WorkId.WIKIDATA}:"
    return next((each.removeprefix(prefix) for each in identifiers if each.startswith(prefix)), "")


def _values(variable: str, numbers: Iterable[str]) -> str:
    return f"VALUES {variable} {{ {' '.join(f'wd:{number}' for number in numbers)} }}"


def _quoted(text: str) -> str:
    """A text for a query. DOIs come from users, so nothing in them may end the text."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
