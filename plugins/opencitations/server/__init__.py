"""Connects OpenCitations, see https://api.opencitations.net/index/v2 and https://api.opencitations.net/meta/v1."""

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from itertools import batched
from urllib.parse import quote

from bibliograph.plugin_api import (
    Answer,
    Citation,
    CitationSource,
    CitationSources,
    Direction,
    FoundCitations,
    NotFound,
    SecretScope,
    SecretService,
    ServiceUnavailable,
    WebService,
    Work,
    WorkId,
    on_start,
    provides,
    work_id,
    work_ids,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import TypeAdapter, ValidationError

ADDRESS = "https://api.opencitations.net"
INDEX = "/index/v2"
META = "/meta/v1/metadata/"
EVIDENCE = "https://w3id.org/oc/index/ci/"
"""Beginning of the address of a citation. Its identifier (OCI) follows"""
TOKEN = "access-token"
MAX_CITING = 10_000
"""If more publications cite an item, the answer is too long"""
DESCRIBED = 20
"""Publications in one request. Their identifiers are part of the address"""
SHOWN_CREATORS = 3
ASKED = (WorkId.DOI, WorkId.PMID)
"""Identifiers by which publications are found"""


class _Citation(Answer):
    oci: str
    citing: str
    """All identifiers of the publication, separated by spaces, such as `omid:br/061 doi:10.1000/x`"""
    cited: str


class _Count(Answer):
    count: str = "0"


class _Work(Answer):
    id: str = ""
    title: str = ""
    author: str = ""
    """`Smith, Jane [orcid:… omid:…]; …`"""
    pub_date: str = ""


_CITATIONS = TypeAdapter(list[_Citation])
_COUNTS = TypeAdapter(list[_Count])
_WORKS = TypeAdapter(list[_Work])


class OpenCitations(CitationSource):
    """The service. Each publication needs up to three requests."""

    id = "opencitations"
    label = "OpenCitations"
    batch_size = 3
    """They are asked for at the same time. OpenCitations allows 180 requests in a minute, and each takes about a second"""

    def __init__(self, web: WebService, token: Callable[[], str | None]):
        """
        Args:
            web: The service
            token: Returns the access token if there is one
        """
        self._web = web
        self._token = token

    def find(self, works: Sequence[Sequence[str]]) -> FoundCitations:
        """The DOI is enough. If OpenCitations does not know it, it does not know the other identifiers either.

        OpenCitations sometimes needs very long for a single publication. This must not end the search for all others.
        """
        asked = [
            (number, identifier)
            for number, identifiers in enumerate(works)
            if (identifier := next((each for each in identifiers if _kind(each) in ASKED), None))
        ]
        found = FoundCitations(citations=[])
        failed: list[ServiceUnavailable] = []
        with ThreadPoolExecutor(self.batch_size) as threads:
            tasks = [
                (identifier, threads.submit(ask, number, identifier))
                for number, identifier in asked
                for ask in (self._cited, self._citing)
            ]
            for identifier, task in tasks:
                try:
                    part = task.result()
                except ServiceUnavailable as error:
                    failed.append(error)
                    found.problems.append(f"{_value(identifier)}: {error}")
                    continue
                found.citations += part.citations
                found.problems += part.problems
        if failed and len(failed) == len(tasks):
            raise failed[0]
        return found

    def _cited(self, number: int, identifier: str) -> FoundCitations:
        citations = self._get(_CITATIONS, f"{INDEX}/references/", identifier)
        return FoundCitations(
            citations=_convert(number, Direction.CITES, [(each.cited, each.oci) for each in citations])
        )

    def _citing(self, number: int, identifier: str) -> FoundCitations:
        count = sum(int(each.count) for each in self._get(_COUNTS, f"{INDEX}/citation-count/", identifier))
        if count > MAX_CITING:
            problem = f"{_value(identifier)}: {count} publications cite it, which are too many to compare"
            return FoundCitations(citations=[], problems=[problem])
        citations = self._get(_CITATIONS, f"{INDEX}/citations/", identifier) if count else []
        return FoundCitations(
            citations=_convert(number, Direction.CITED_BY, [(each.citing, each.oci) for each in citations])
        )

    def describe(self, works: Sequence[Work]) -> list[Work]:
        """The index has only identifiers. The descriptions are in another database."""
        known: dict[str, _Work] = {}
        asked = [each for work in works for each in work.ids[:1] if _kind(each) in ASKED]
        for batch in batched(asked, DESCRIBED, strict=False):
            # Two underscores separate the identifiers
            for found in self._get(_WORKS, META, *(each for each in batch if "__" not in each)):
                known |= dict.fromkeys(_ids(found.id), found)
        return [_described(work, known.get(work.ids[0])) for work in works]

    def _get[T](self, model: TypeAdapter[list[T]], path: str, *identifiers: str) -> list[T]:
        if not identifiers:
            return []
        token = self._token()
        try:
            answer = self._web.get_json(
                path + "__".join(quote(each, safe=":/") for each in identifiers),
                headers={"Authorization": token} if token else {},
            )
        except NotFound:
            return []
        try:
            return model.validate_python(answer)
        except ValidationError as error:
            raise ServiceUnavailable("The answer of OpenCitations cannot be read") from error


class Plugin(BasePlugin, CitationSources):
    """The server side of the plugin. It has no client side."""

    @on_start
    def register_token(self) -> None:
        """OpenCitations also works without a token, but asks for one to know how much it is used."""
        self.context.secrets.register(
            SecretService(
                TOKEN,
                {"en": "OpenCitations"},
                SecretScope.INSTALLATION,
                description={
                    "en": "Optional. OpenCitations counts its users with these free tokens, which helps it to get funding.",
                    "de": "Optional. OpenCitations zählt mit diesen kostenlosen Token seine Nutzer, was bei der Finanzierung hilft.",
                },
                help_url="https://opencitations.net/accesstoken",
            )
        )

    @provides(CitationSources)
    def sources(self) -> CitationSources:
        """The plugin `citation_data` asks for them."""
        web = self.context.web("OpenCitations", ADDRESS)
        self._source = OpenCitations(web, lambda: self.context.secrets.find(TOKEN, None))
        return self

    def citation_sources(self) -> Sequence[CitationSource]:
        """Only one."""
        return (self._source,)


def _kind(identifier: str) -> str:
    return identifier.partition(":")[0]


def _value(identifier: str) -> str:
    return identifier.partition(":")[2]


def _ids(text: str) -> list[str]:
    """The identifiers that we can compare. OpenCitations has others too, such as its own."""
    found = []
    for each in text.split():
        kind, _, value = each.partition(":")
        if kind in tuple(WorkId):
            found.append(work_id(WorkId(kind), value))
    return work_ids(found)


def _convert(asked: int, direction: Direction, others: Sequence[tuple[str, str]]) -> list[Citation]:
    """Citations of publications that have an identifier, from their identifiers and the OCI."""
    return [
        Citation(asked=asked, direction=direction, other=Work(ids=identifiers), source=EVIDENCE + quote(oci))
        for text, oci in others
        if (identifiers := _ids(text))
    ]


def _described(work: Work, found: _Work | None) -> Work:
    if found is None:
        return work
    names = [name for each in found.author.split(";") if (name := each.partition("[")[0].partition(",")[0].strip())]
    creators = ", ".join(names[:SHOWN_CREATORS]) + (" et al." if len(names) > SHOWN_CREATORS else "")
    return work.model_copy(update={"title": found.title, "creators": creators, "year": found.pub_date[:4]})
