"""Asks services which publications cite each other, and adds these relations to items. Plugins connect the services with `CitationSources`."""

import asyncio
from collections.abc import Callable, Sequence
from itertools import batched
from threading import Event

from bibliograph.plugin_api import (
    CitationSource,
    CitationSources,
    CurrentUser,
    Direction,
    InvalidRequest,
    Iri,
    Item,
    ItemChange,
    JobContext,
    LibraryContent,
    LibraryStore,
    NotFound,
    Permission,
    Right,
    Status,
    Work,
    get,
    job,
    post,
    work_address,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field, JsonValue

from .matching import Known, ids_of, join_label, label_of
from .relations import add_citation, cites

MAX_ITEMS = 500
MAX_LINKS = 500
"""Relations in one request"""
MAX_ADDRESSES = 10
ATTEMPTS = 3
"""How often a change is tried again if somebody else was faster"""


class SourceInfo(BaseModel):
    """A service that knows citations."""

    id: str
    label: str


class Search(BaseModel):
    """What to ask a service."""

    source: str
    items: list[str] = Field(min_length=1, max_length=MAX_ITEMS)


class SearchJob(Search):
    """The parameters of the job."""

    library: str
    username: str


class Started(BaseModel):
    """A job that was started. Events tell about its progress."""

    job: str


class Publication(BaseModel):
    """One end of a citation."""

    key: str = ""
    """Empty if it is not in the library"""
    label: str
    addresses: list[Iri] = Field(default=[], max_length=MAX_ADDRESSES)
    """What stands for it in the knowledge graph, the best one first"""


class Link(BaseModel):
    """One publication cites another one. The citing one is always in the library."""

    citing: Publication
    cited: Publication
    source: Iri


class Found(BaseModel):
    """The result of the job. Nothing is stored."""

    library: str
    links: list[Link]
    """Those that the library does not have yet. First those between items of the library"""
    present: int
    """How many citations the library has already"""
    unknown: int
    """Items without an identifier that a service could know"""
    citing_elsewhere: int
    """How many publications that are not in the library cite the items"""
    cited_elsewhere: int
    """The same for publications that the items cite. If only one item was asked for, `links` contains them"""
    problems: list[str]


class NewLinks(BaseModel):
    """Relations to add."""

    links: list[Link] = Field(min_length=1, max_length=MAX_LINKS)


class Added(BaseModel):
    """What has happened."""

    added: int
    problems: list[str]


class Stopped(Exception):
    """The user has cancelled the job."""


class Plugin(BasePlugin):
    """The server side of the plugin."""

    def _sources(self) -> dict[str, CitationSource]:
        services = self.context.services(CitationSources)
        return {source.id: source for plugin in services for source in plugin.citation_sources()}

    @get("/sources")
    def list_sources(self) -> list[SourceInfo]:
        """All services, sorted by name."""
        sources = sorted(self._sources().values(), key=lambda source: source.label.casefold())
        return [SourceInfo(id=source.id, label=source.label) for source in sources]

    @post("/libraries/{library}/searches", Permission.EDIT)
    async def search(self, library: str, wanted: Search, user: CurrentUser) -> Started:
        """Ask a service what items cite, and what cites them."""
        if wanted.source not in self._sources():
            raise InvalidRequest(f"There is no service '{wanted.source}'")
        params = SearchJob(**wanted.model_dump(), library=library, username=user.username)
        started = await self.context.submit_job("find", params, user)
        return Started(job=started.id)

    @job("find", max_concurrent=4)
    async def find(self, context: JobContext, params: SearchJob) -> JsonValue:
        """Compare what the service knows with the library."""
        stopped = Event()
        try:
            found = await asyncio.to_thread(self._find, context, params, stopped)
        finally:
            # A thread cannot be cancelled, but it can stop before the next request
            stopped.set()
        return found.model_dump(mode="json")

    def _find(self, context: JobContext, params: SearchJob, stopped: Event) -> Found:
        user = self.context.access.find_user(params.username)
        self.context.access.require(user, params.library, Right.EDIT)
        source = self._sources().get(params.source)
        if source is None:
            raise InvalidRequest("The service was switched off")
        content = self.context.service(LibraryStore).open(params.library, user)

        def check() -> None:
            if stopped.is_set():
                raise Stopped

        def progress(done: int, total: int) -> None:
            check()
            context.report_threadsafe(done=done, total=total)

        known = Known(content, check)
        return _Comparison(params, content, source, known).run(progress)

    @post("/libraries/{library}/relations", Permission.EDIT)
    def add_relations(self, library: str, wanted: NewLinks, user: CurrentUser) -> Added:
        """Add citations to the items that cite."""
        content = self.context.service(LibraryStore).open(library, user)
        if not content.schema.statements:
            raise InvalidRequest("Items in this library cannot have relations")
        by_item: dict[str, list[Link]] = {}
        for link in wanted.links:
            if not link.citing.key or not (link.cited.key or link.cited.addresses):
                raise InvalidRequest("A citation needs two publications")
            if link.citing.key != link.cited.key:
                by_item.setdefault(link.citing.key, []).append(link)
        added = 0
        problems: list[str] = []
        waiting = by_item
        for _ in range(ATTEMPTS):
            items = content.get(list(waiting))
            changes = [_change(item, waiting[item.key]) for item in items]
            conflicts: dict[str, list[Link]] = {}
            for result in content.save([change for change in changes if change]):
                if result.status is Status.SAVED:
                    added += len(waiting[result.key])
                elif result.status is Status.CONFLICT:
                    conflicts[result.key] = waiting[result.key]
                else:
                    problems.append(f"{waiting[result.key][0].citing.label}: {result.message}")
            missing = waiting.keys() - {item.key for item in items}
            problems += [f"{waiting[key][0].citing.label}: the item does not exist any more" for key in missing]
            waiting = conflicts
            if not waiting:
                break
        problems += [f"{links[0].citing.label}: somebody else is changing the item" for links in waiting.values()]
        return Added(added=added, problems=problems)


def _change(item: Item, links: Sequence[Link]) -> ItemChange | None:
    statements = item.statements
    for link in links:
        statements = add_citation(statements, link.cited.key, link.cited.addresses, link.source)
    if statements == item.statements:
        return None
    return ItemChange(key=item.key, version=item.version, statements=statements)


class _Comparison:
    """Compares the answers of a service with a library."""

    def __init__(self, params: SearchJob, content: LibraryContent, source: CitationSource, known: Known):
        self._library = params.library
        self._schema = content.schema
        self._source = source
        self._known = known
        self._items = known.items(params.items)
        if not self._items:
            raise NotFound("The items do not exist any more")
        self._found: dict[tuple[str, str], str] = {}
        """The evidence, by the keys of the two items"""
        self._elsewhere: dict[tuple[str, ...], tuple[Work, str]] = {}
        """What the items cite and the library does not have, with the evidence"""
        self._citing_elsewhere: set[tuple[str, ...]] = set()
        self._problems: list[str] = []

    def run(self, progress: Callable[[int, int], None]) -> Found:
        identified = [(key, ids) for key, item in self._items.items() if (ids := ids_of(item, self._schema))]
        done = 0
        progress(done, len(identified))
        for batch in batched(identified, self._source.batch_size, strict=False):
            answer = self._source.find([ids for _, ids in batch])
            self._problems += answer.problems
            for citation in answer.citations:
                self._note(batch[citation.asked][0], citation.direction, citation.other, citation.source)
            done += len(batch)
            progress(done, len(identified))
        links, present = self._links()
        return Found(
            library=self._library,
            links=links,
            present=present,
            unknown=len(self._items) - len(identified),
            citing_elsewhere=len(self._citing_elsewhere),
            cited_elsewhere=len(self._elsewhere),
            problems=list(dict.fromkeys(self._problems)),
        )

    def _note(self, key: str, direction: Direction, other: Work, source: str) -> None:
        match = self._known.find(other.ids)
        if match == key:
            return
        if match:
            pair = (key, match) if direction is Direction.CITES else (match, key)
            self._found.setdefault(pair, source)
        elif direction is Direction.CITES:
            self._elsewhere.setdefault(tuple(other.ids), (other, source))
        else:
            self._citing_elsewhere.add(tuple(other.ids))

    def _links(self) -> tuple[list[Link], int]:
        """New citations, and how many the library has already."""
        items = self._items | self._known.items([key for pair in self._found for key in pair if key not in self._items])
        links = []
        present = 0
        for (citing, cited), source in self._found.items():
            # An item can have been deleted in the meantime
            if citing not in items or cited not in items:
                continue
            if cites(items[citing], (cited, f"{self._library}/{cited}")):
                present += 1
            else:
                ends = [self._publication(items[key]) for key in (citing, cited)]
                links.append(Link(citing=ends[0], cited=ends[1], source=source))
        links.sort(key=lambda link: (link.citing.label.casefold(), link.cited.label.casefold()))
        if len(self._items) > 1:
            return links, present
        return self._add_elsewhere(links, present)

    def _add_elsewhere(self, links: list[Link], present: int) -> tuple[list[Link], int]:
        [item] = self._items.values()
        citing = self._publication(item)
        missing = []
        for work, source in self._elsewhere.values():
            addresses = _addresses(work.ids)
            if not addresses:
                continue
            if cites(item, addresses):
                present += 1
            else:
                missing.append((work, addresses, source))
        described = self._source.describe([work for work, _, _ in missing])
        others = [
            Link(
                citing=citing,
                cited=Publication(
                    label=join_label(work.creators, work.year, work.title) or addresses[0], addresses=addresses
                ),
                source=source,
            )
            for work, (_, addresses, source) in zip(described, missing, strict=True)
        ]
        return [*links, *sorted(others, key=lambda link: link.cited.label.casefold())], present

    def _publication(self, item: Item) -> Publication:
        addresses = _addresses(ids_of(item, self._schema))
        return Publication(key=item.key, label=label_of(item, self._schema) or item.key, addresses=addresses)


def _addresses(identifiers: Sequence[str]) -> list[str]:
    return [address for each in identifiers if (address := work_address(each))][:MAX_ADDRESSES]
