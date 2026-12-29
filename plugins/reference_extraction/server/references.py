"""Describes the references that were found, from the view of the library that the user works with."""

from collections.abc import Sequence

from bibliograph.plugin_api import (
    ExtractedReference,
    Item,
    KeptReference,
    KeptReferences,
    LibraryContent,
    LibraryStore,
    PluginContext,
    PublicationIndexes,
    ReferenceState,
    User,
    adapt,
    cites,
    describe,
    ids_of,
    publication_of,
    work_address,
)
from reference_matching import Index, Work

from .archive import Archive, Citation, Matches, as_item
from .records import Records


class References(KeptReferences):
    """Compares the kept references with libraries. This happens for each request, because libraries change."""

    def __init__(self, context: PluginContext, archive: Archive, indexes: PublicationIndexes, records: Records):
        self._context = context
        self._archive = archive
        self._indexes = indexes
        self._records = records

    def cited_by(self, user: User, library: str, key: str) -> list[KeptReference]:
        """What was found in the PDFs of an item."""
        citations = self._archive.cited_by(library, key)
        if not citations:
            return []
        return self.describe(library, key, self._context.service(LibraryStore).open(library, user), citations)

    def describe(
        self, library: str, key: str, content: LibraryContent, citations: Sequence[Citation]
    ) -> list[KeptReference]:
        """What the user sees of some citations of an item."""
        if not citations:
            return []
        entries, archive = self._archive.entries(citation.entry for citation in citations)
        works = {entry: publication_of(item, archive.schema) for entry, item in entries.items()}
        matches = self._archive.matches(works, library)

        def find(index: Index) -> dict[str, tuple[ReferenceState, str]]:
            return {entry: _find(index, work, matches.get(entry), key) for entry, work in works.items()}

        states = self._indexes.use(library, content, find)
        # What a user has decided can be about an item that does not exist any more
        decided = [found.same[0] for found in matches.values() if found.same]
        present = {item.key for item in content.get(decided) if not item.trashed}
        for entry, found in matches.items():
            same = next((each for each in found.same if each in present), None)
            if same:
                states[entry] = (ReferenceState.KNOWN, same)
        records = self._records.states(entries, archive.schema)
        citing = next(iter(content.get([key])), None)
        result = []
        for citation in citations:
            item = entries.get(citation.entry)
            if item is None:
                continue
            state, target = states[citation.entry]
            addresses = [address for each in ids_of(item, archive.schema) if (address := work_address(each))]
            objects = [*addresses, *((target, f"{library}/{target}") if state is ReferenceState.KNOWN else ())]
            if citing and cites(citing, objects):
                state = ReferenceState.LINKED
            creators, year, title = describe(item, archive.schema)
            known, record = records[citation.entry]
            result.append(
                KeptReference(
                    id=citation.id,
                    state=state,
                    key=target,
                    addresses=addresses,
                    creators=creators,
                    year=year,
                    title=title,
                    text=citation.text,
                    places=citation.places,
                    service=citation.service,
                    found=citation.found,
                    record=known,
                    database=record.database if record else "",
                    record_page=record.page if record else "",
                )
            )
        return result

    def citing(self, user: User, library: str, key: str) -> list[tuple[str, str]]:
        """The items in whose PDFs this item was found."""
        content = self._context.service(LibraryStore).open(library, user)
        items = content.get([key])
        if not items:
            return []
        allowed = {access.id for access in self._context.access.libraries(user)}
        citations = self._archive.citing(self._archive.entries_of(items[0], library, content))
        found = ((citation.library, citation.item) for citation in citations if citation.library in allowed)
        return [each for each in dict.fromkeys(found) if each != (library, key)]

    def without(
        self, citing: Item, content: LibraryContent, references: Sequence[ExtractedReference]
    ) -> list[ExtractedReference]:
        """Leave out the citing publication itself, which some services find at the beginning of the PDF."""
        own = Index()
        own.put(citing.key, publication_of(citing, content.schema))
        works = [_work(reference, content) for reference in references]
        return [
            reference
            for reference, work in zip(references, works, strict=True)
            if not (own.same(work) or own.similar(work))
        ]

    def only_known(
        self, library: str, content: LibraryContent, references: Sequence[ExtractedReference]
    ) -> list[ExtractedReference]:
        """The references that the library has, for certain or probably."""
        works = [_work(reference, content) for reference in references]

        def find(index: Index) -> list[bool]:
            return [bool(index.same(work) or index.similar(work)) for work in works]

        known = self._indexes.use(library, content, find)
        return [reference for reference, is_known in zip(references, known, strict=True) if is_known]


def _find(index: Index, work: Work, matches: Matches | None, citing: str) -> tuple[ReferenceState, str]:
    different = [citing, *(matches.different if matches else ())]
    same = index.same(work)
    if same and same not in different:
        return ReferenceState.KNOWN, same
    similar = index.similar(work, but_not=different)
    return (ReferenceState.SIMILAR, similar) if similar else (ReferenceState.UNKNOWN, "")


def _work(reference: ExtractedReference, content: LibraryContent) -> Work:
    change = adapt(reference.item, content.schema)
    return publication_of(as_item(change), content.schema) if change else Work()
