"""Asks OpenAlex which publications cite each other. Each work there has a list of the works that it cites."""

from collections.abc import Callable, Iterable, Iterator, Sequence
from itertools import batched

from bibliograph.plugin_api import (
    Answer,
    Citation,
    CitationSource,
    Direction,
    FoundCitations,
    ServiceUnavailable,
    WebService,
    WorkId,
    short_creators,
    split_name,
    work_address,
    work_id,
    work_ids,
)
from bibliograph.plugin_api import Work as OtherWork

from .convert import Authorship

FILTERS = {WorkId.DOI: "doi", WorkId.PMID: "pmid", WorkId.OPENALEX: "openalex"}
"""Identifiers by which publications are found, and the names of the conditions"""
MAX_VALUES = 100
"""OpenAlex allows no more values in one condition"""
PAGE_SIZE = 100
MAX_RESULTS = 10_000
"""Without a key, OpenAlex refuses to continue a list with a cursor, and its numbered pages end here"""
MAX_TOGETHER = 8000
"""How many publications may cite those that are asked for together. The numbers in OpenAlex are not exact"""
MAX_CITING = 5000
"""If more publications cite an item, too many requests are necessary"""

type Parameters = dict[str, str | int]


class _Ids(Answer):
    openalex: str = ""
    doi: str = ""
    pmid: str = ""


class _Work(Answer):
    id: str
    ids: _Ids = _Ids()
    display_name: str = ""
    publication_year: int | None = None
    authorships: list[Authorship] = []
    cited_by_count: int = 0
    referenced_works: list[str] = []


class _Meta(Answer):
    count: int = 0


class _Works(Answer):
    meta: _Meta = _Meta()
    results: list[_Work]


class OpenAlexCitations(CitationSource):
    """The lists of cited works in OpenAlex."""

    id = "openalex"
    label = "OpenAlex"
    batch_size = 20

    def __init__(self, web: WebService, key: Callable[[], Parameters]):
        """
        Args:
            web: The service
            key: Returns the parameter with the key if there is one
        """
        self._web = web
        self._key = key

    def find(self, works: Sequence[Sequence[str]]) -> FoundCitations:
        """All publications are asked for together: which works they are, what they cite, and what cites them."""
        asked = self._resolve(works)
        found = FoundCitations(citations=[])
        failed: list[ServiceUnavailable] = []
        for direction, ask in ((Direction.CITES, self._cited), (Direction.CITED_BY, self._citing)):
            try:
                part = ask(asked)
            except ServiceUnavailable as error:
                failed.append(error)
                what = "that are cited" if direction is Direction.CITES else "that cite"
                found.problems.append(f"Some publications {what} are missing: {error}")
                continue
            found.citations += part.citations
            found.problems += part.problems
        if len(failed) == 2:
            raise failed[0]
        return found

    def describe(self, works: Sequence[OtherWork]) -> list[OtherWork]:
        """Title, authors and year."""
        numbers = [_number(work.ids) for work in works]
        known = {
            _name(work): work
            for work in self._list("openalex", filter(None, numbers), "id,display_name,publication_year,authorships")
        }
        return [_described(work, known.get(number)) for work, number in zip(works, numbers, strict=True)]

    def _resolve(self, works: Sequence[Sequence[str]]) -> dict[str, tuple[_Work, list[int]]]:
        """The works by their number, with the places of the publications in the list."""
        places: dict[str, list[int]] = {}
        for place, identifiers in enumerate(works):
            for each in identifiers:
                places.setdefault(each, []).append(place)
        found: dict[str, tuple[_Work, list[int]]] = {}
        for kind, condition in FILTERS.items():
            values = [each.partition(":")[2] for each in places if each.startswith(f"{kind}:")]
            # A comma would start another condition, and a vertical bar another value
            usable = [value for value in values if "," not in value and "|" not in value]
            for work in self._list(condition, usable, "id,ids,cited_by_count,referenced_works"):
                own = sorted({place for each in _ids(work) for place in places.get(each, ())})
                if own:
                    found[_name(work)] = (work, own)
        return found

    def _cited(self, asked: dict[str, tuple[_Work, list[int]]]) -> FoundCitations:
        numbers = dict.fromkeys(_last(each) for work, _ in asked.values() for each in work.referenced_works)
        others = {_name(work): OtherWork(ids=_ids(work)) for work in self._list("openalex", numbers, "id,ids")}
        return FoundCitations(
            citations=[
                Citation(asked=place, direction=Direction.CITES, other=others[number], source=_address(name))
                for name, (work, places) in asked.items()
                for number in map(_last, work.referenced_works)
                if number in others
                for place in places
            ]
        )

    def _citing(self, asked: dict[str, tuple[_Work, list[int]]]) -> FoundCitations:
        found = FoundCitations(citations=[])
        groups: list[list[str]] = []
        size = MAX_TOGETHER
        for name, (work, _) in asked.items():
            if work.cited_by_count > MAX_CITING:
                label = _ids(work)[0].partition(":")[2]
                found.problems.append(
                    f"{label}: {work.cited_by_count} publications cite it, which are too many to compare"
                )
            elif work.cited_by_count:
                if size + work.cited_by_count > MAX_TOGETHER:
                    groups.append([])
                    size = 0
                groups[-1].append(name)
                size += work.cited_by_count
        for group in groups:
            for work in self._list("cites", group, "id,ids,referenced_works"):
                other = OtherWork(ids=_ids(work))
                cited = set(map(_last, work.referenced_works))
                found.citations += [
                    Citation(asked=place, direction=Direction.CITED_BY, other=other, source=_address(_name(work)))
                    for name in group
                    if name in cited
                    for place in asked[name][1]
                ]
        return found

    def _list(self, condition: str, values: Iterable[str], fields: str) -> Iterator[_Work]:
        """The works with one of these values."""
        for batch in batched(values, MAX_VALUES, strict=False):
            yield from self._pages({"filter": f"{condition}:{'|'.join(batch)}", "select": fields})

    def _pages(self, parameters: Parameters) -> Iterator[_Work]:
        """All works that fulfil the condition."""
        for number in range(1, MAX_RESULTS // PAGE_SIZE + 1):
            page: Parameters = {"per_page": PAGE_SIZE, "page": number}
            answer = self._web.get(_Works, "/works", parameters | page | self._key())
            if answer.meta.count > MAX_RESULTS:
                raise ServiceUnavailable(f"OpenAlex has found {answer.meta.count} publications, which are too many")
            yield from answer.results
            if number * PAGE_SIZE >= answer.meta.count:
                break


def _last(address: str) -> str:
    return address.rpartition("/")[2]


def _name(work: _Work) -> str:
    """The number, such as `W1`."""
    return _last(work.id)


def _address(name: str) -> str:
    return work_address(f"{WorkId.OPENALEX}:{name}")


def _ids(work: _Work) -> list[str]:
    return work_ids(
        [
            work_id(WorkId.DOI, work.ids.doi),
            work_id(WorkId.PMID, _last(work.ids.pmid)),
            work_id(WorkId.OPENALEX, work.id),
        ]
    )


def _number(identifiers: Iterable[str]) -> str:
    prefix = f"{WorkId.OPENALEX}:"
    return next((each.removeprefix(prefix) for each in identifiers if each.startswith(prefix)), "")


def _described(work: OtherWork, found: _Work | None) -> OtherWork:
    if found is None:
        return work
    names = [each.raw_author_name or each.author.display_name for each in found.authorships]
    creators = short_creators([split_name(name)[0] for name in names])
    year = str(found.publication_year or "")
    return work.model_copy(update={"title": found.display_name, "creators": creators, "year": year})
