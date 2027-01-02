"""Keeps the graphs up to date, which are a copy of the libraries, and lets queries run on them.

Each library has two graphs: one with what is said about its items, and one about the entries that the items mention. If a
query covers several libraries, the graphs of entries are merged first, so that nothing is found twice. Private statements
are in two more graphs of the same kind, which a query gets only if the user may see them. Who has created and changed items
is there too.
"""

import threading
from collections import deque
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import batched

from bibliograph.plugin_api import (
    Authorities,
    Contribution,
    Entity,
    Item,
    ItemQuery,
    KnownPerson,
    LibraryContent,
    LibraryStore,
    PrivatePredicates,
    ServiceUnavailable,
    recorded_people,
)
from pyoxigraph import NamedNode

from .addresses import Addresses, node
from .describe import Described, describe_for_queries
from .entries import Entries, Representatives, describe_entries
from .facts import Fact, quads
from .people import Directory, KnownPeople, Person, describe_accounts, describe_contributions
from .process import SECONDS, Answer, GraphProcess, read_answer

BATCH = 500
PARALLEL = 2
"""How many queries may run at the same time"""
IDLE = 900
"""Seconds without a query after which the graphs are dropped"""


@dataclass
class _KnownItem:
    """What has to be remembered of an item that is in the graph."""

    public: Described
    """Without its `facts`, like `private`"""
    private: Described
    chosen: dict[str, str]
    """The addresses that stood for its entries when it was described"""
    people: frozenset[str]
    """Who has created and changed it"""
    is_private: bool
    """Whether the graph with private statements mentions it"""


@dataclass
class _Copy:
    """What is known about the graphs of a library."""

    graph: str
    entries: str
    private: str
    private_entries: str
    predicates: frozenset[str]
    """Those that were private when the graphs were built"""
    version: int = 0
    items: dict[str, _KnownItem] = field(default_factory=dict)
    chosen: Representatives = field(default_factory=Representatives)
    own: dict[str, Entity] = field(default_factory=dict)
    people: KnownPeople = field(default_factory=lambda: KnownPeople({}))
    recorded: dict[str, KnownPerson] = field(default_factory=dict)
    """The same people as the library knows them"""
    is_new: bool = True
    has_new_names: bool = True


class Copies:
    """The graphs of all libraries that were queried lately."""

    def __init__(
        self,
        store: Callable[[], LibraryStore],
        authorities: Callable[[], Sequence[Authorities]],
        addresses: Callable[[str], Addresses],
        private: Callable[[], PrivatePredicates],
        directory: Callable[[], Directory],
    ):
        self._store = store
        self._addresses = addresses
        self._private = private
        self._directory = directory
        self._entries = Entries(authorities)
        self._copies: dict[str, _Copy] = {}
        self._process: GraphProcess | None = None
        self._lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(PARALLEL)
        self._timer: threading.Timer | None = None
        self._news: deque[tuple[str, tuple[str, ...]]] = deque()

    # Events. They only take a note, because the lock can be in use for a while

    def renew_names(self, pids: tuple[str, ...]) -> None:
        """The authority files have other names, for all entries if none is stated."""
        self._news.append(("names", pids))

    def forget(self, library: str) -> None:
        """The library was deleted, or has another history now."""
        self._news.append(("library", (library,)))

    def forget_all(self) -> None:
        """Something has changed in all libraries that their versions do not show."""
        self._news.append(("everything", ()))

    def close(self) -> None:
        """Drop all graphs. The next query builds them again."""
        with self._lock:
            self._drop()

    # Queries

    def query(
        self,
        libraries: Sequence[str],
        text: str,
        prefixes: Mapping[str, str],
        *,
        labels: bool,
        private: Collection[str] = (),
    ) -> Answer:
        """Answer a query. The caller has checked the rights to the libraries.

        Args:
            libraries: What to search, at least one
            text: SPARQL
            prefixes: Those that a query need not declare
            labels: Whether the answer contains names
            private: Those of the libraries whose private statements the query finds too

        Raises:
            InvalidRequest: If the query is wrong or needs too much
            ServiceUnavailable: If there are too many queries at the same time
        """
        if not self._slots.acquire(timeout=2 * SECONDS):
            raise ServiceUnavailable("There are too many queries at the moment. Please try again later")
        try:
            with self._lock:
                try:
                    output = self._start(libraries, text, prefixes, labels=labels, private=private)
                except OSError:
                    # The process has ended, for example because the system had no memory left
                    self._drop()
                    output = self._start(libraries, text, prefixes, labels=labels, private=private)
            return read_answer(output)
        except OSError as error:
            raise ServiceUnavailable("The graph cannot be built, perhaps because there is not enough memory") from error
        finally:
            self._slots.release()

    def _start(
        self,
        libraries: Sequence[str],
        text: str,
        prefixes: Mapping[str, str],
        *,
        labels: bool,
        private: Collection[str],
    ) -> int:
        self._process = process = self._process or GraphProcess()
        self._read_news(process)
        self._drop_later()
        copies = [self._update(process, library) for library in libraries]
        more = [copy for library, copy in zip(libraries, copies, strict=True) if library in private]
        return process.start_query(
            text,
            graphs=[*(copy.graph for copy in copies), *(copy.private for copy in more)],
            entries=[*(copy.entries for copy in copies), *(copy.private_entries for copy in more)],
            base=copies[0].graph,
            prefixes=prefixes,
            labels=labels,
        )

    # Copying

    def _read_news(self, process: GraphProcess) -> None:
        while self._news:
            kind, ids = self._news.popleft()
            if kind == "library":
                self._remove(process, ids[0])
                continue
            if kind == "everything":
                for library in list(self._copies):
                    self._remove(process, library)
                continue
            self._entries.forget(ids)
            for copy in self._copies.values():
                copy.has_new_names = True

    def _update(self, process: GraphProcess, library: str) -> _Copy:
        """Bring the graphs of a library to the present state."""
        addresses = self._addresses(library)
        graph = node(addresses.of("")).value
        copy = self._copies.get(library)
        predicates = self._private()
        if copy and (copy.graph, copy.predicates) != (graph, predicates.all):
            self._remove(process, library)
            copy = None
        copy = copy or _Copy(
            graph,
            f"urn:bibliograph:entries:{library}",
            f"urn:bibliograph:private:{library}",
            f"urn:bibliograph:private-entries:{library}",
            predicates.all,
        )
        try:
            self._copies[library] = copy
            self._fetch(process, library, copy, addresses, predicates)
        except BaseException:
            # What was sent is not complete
            self._copies.pop(library, None)
            copy.is_new = True
            process.replace(copy.graph, [], None)
            process.replace(copy.private, [], None)
            raise
        return copy

    def _fetch(
        self, process: GraphProcess, library: str, copy: _Copy, addresses: Addresses, private: PrivatePredicates
    ) -> None:
        content = self._store().open(library, None)
        changes = content.changes(copy.version)
        keys = content.find_keys(ItemQuery()) if copy.is_new else [*changes.items, *changes.deleted_items]
        copy.has_new_names |= copy.is_new
        waiting = dict.fromkeys(keys)
        directory = self._directory()
        people = dict(directory.look_up({person: copy.recorded[person] for person in copy.people.people}).people)
        moved = {person for person, each in people.items() if each.address != copy.people.people[person].address}
        if moved:
            waiting |= dict.fromkeys(key for key, item in copy.items.items() if item.people & moved)
        while waiting:
            for batch in batched(list(waiting), BATCH, strict=False):
                # Without a copy of the library, each batch would ask the other system again
                contributions = content.contributions(batch) if content.can_read_all() else {}
                found = recorded_people(each for some in contributions.values() for each in some)
                new = {person: known for person, known in found.items() if person not in people}
                copy.recorded |= new
                people |= directory.look_up(new).people
                described = self._describe(
                    process, library, copy, addresses, private, content, batch, contributions, people
                )
                for parent in described:
                    waiting.setdefault(parent)
                for key in batch:
                    del waiting[key]
            if waiting:
                continue
            # Somebody can have removed a link, and items from before do not know those that were added later
            copy.chosen = Representatives(
                use.pids for item in copy.items.values() for part in (item.public, item.private) for use in part.uses
            )
            waiting = dict.fromkeys(
                key
                for key, item in copy.items.items()
                if any(copy.chosen(pid) != before for pid, before in item.chosen.items())
            )
        copy.version, copy.is_new = changes.version, False
        known_people = directory.look_up(
            {person: copy.recorded[person] for item in copy.items.values() for person in item.people} if people else {}
        )
        if known_people != copy.people:
            copy.people, copy.has_new_names = known_people, True
        own = {entity.pid: entity for entity in content.entities()}
        if copy.has_new_names or own != copy.own:
            copy.own = own
            self._describe_entries(process, copy)

    def _describe(
        self,
        process: GraphProcess,
        library: str,
        copy: _Copy,
        addresses: Addresses,
        private: PrivatePredicates,
        content: LibraryContent,
        keys: Sequence[str],
        contributions: Mapping[str, Sequence[Contribution]],
        people: Mapping[str, Person],
    ) -> list[str]:
        """Replace items in the graph, and return those that notes among them belong to: relations can be in a note."""
        found = {item.key: item for item in content.get(keys)}
        for each in found.values():
            for pids in (*each.pids.values(), *(creator.pids for creator in each.creators)):
                copy.chosen.join(pids)
        facts: list[Fact] = []
        private_facts: list[Fact] = []
        present: list[str] = []
        private_present: list[str] = []
        for key in keys:
            before = copy.items.pop(key, None)
            address = node(addresses.of(key)).value
            if before:
                present.append(address)
                if before.is_private:
                    private_present += [address, *(f"_:{name}" for name in before.private.names)]
            item = found.get(key)
            if item and _is_reference(item):
                public, hidden = describe_for_queries(item, content.schema, addresses, library, copy.chosen, private)
                done = contributions.get(key, ())
                hidden.facts += describe_contributions(node(address), done, people, f"p{library}.{key}")
                chosen = {pid: copy.chosen(pid) for use in (*public.uses, *hidden.uses) for pid in use.pids}
                copy.items[key] = _KnownItem(
                    replace(public, facts=[]),
                    replace(hidden, facts=[]),
                    chosen,
                    frozenset(each.person for each in done),
                    bool(hidden.facts),
                )
                facts += public.facts
                private_facts += hidden.facts
            if before != copy.items.get(key):
                copy.has_new_names = True
        process.replace(copy.graph, quads(facts, NamedNode(copy.graph)), present)
        if private_facts or private_present:
            process.replace(copy.private, quads(private_facts, NamedNode(copy.private)), private_present)
        return [item.parent for item in found.values() if item.parent and item.parent not in found]

    def _describe_entries(self, process: GraphProcess, copy: _Copy) -> None:
        facts = self._facts_about_entries(copy, [item.public for item in copy.items.values()])
        private = self._facts_about_entries(copy, [item.private for item in copy.items.values()])
        private |= dict.fromkeys(describe_accounts(copy.people, copy.chosen))
        process.replace(copy.entries, quads(facts, NamedNode(copy.entries)))
        new = [fact for fact in private if fact not in facts]
        process.replace(copy.private_entries, quads(new, NamedNode(copy.private_entries)))
        copy.has_new_names = False

    def _facts_about_entries(self, copy: _Copy, parts: Sequence[Described]) -> dict[Fact, None]:
        uses = [use for part in parts for use in part.uses]
        known = self._entries.look_up({pid for use in uses for pid in use.pids})
        facts = dict.fromkeys(describe_entries(uses, copy.own, known, copy.chosen))
        return facts | dict.fromkeys(fact for part in parts for fact in part.others)

    # Ending

    def _remove(self, process: GraphProcess, library: str) -> None:
        copy = self._copies.pop(library, None)
        if copy:
            for graph in (copy.graph, copy.entries, copy.private, copy.private_entries):
                process.replace(graph, [])

    def _drop_later(self) -> None:
        if self._timer:
            self._timer.cancel()
        self._timer = threading.Timer(IDLE, self.close)
        self._timer.daemon = True
        self._timer.start()

    def _drop(self) -> None:
        if self._timer:
            self._timer.cancel()
            self._timer = None
        if self._process:
            self._process.stop()
            self._process = None
        self._copies.clear()


def _is_reference(item: Item) -> bool:
    return not item.trashed and not item.parent and item.type not in ("note", "attachment")
