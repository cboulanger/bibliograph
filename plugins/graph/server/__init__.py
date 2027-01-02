"""Items as a part of a knowledge graph: export as RDF, permanent addresses, relations as text, and queries."""

from collections.abc import Callable, Mapping, Sequence
from typing import Annotated, Literal

from bibliograph.plugin_api import (
    Authorities,
    ContributionsDeleted,
    CurrentUser,
    FileFormat,
    FileFormats,
    Forbidden,
    InvalidRequest,
    Item,
    ItemAddresses,
    LibraryDeleted,
    LibraryRestored,
    LibraryStore,
    NamesChanged,
    NotFound,
    Permission,
    PluginSettings,
    Right,
    Schema,
    SettingField,
    SettingOption,
    Statement,
    User,
    Vocabularies,
    Vocabulary,
    get,
    on,
    on_start,
    post,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from fastapi import Header, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, JsonValue
from pyoxigraph import RdfFormat, serialize

from .addresses import Addresses, item_at
from .copies import Copies
from .describe import PREFIXES, describe
from .facts import Fact, triples, without_qualifiers
from .ontologies import read_vocabularies
from .people import Directory
from .process import Answer
from .queries import MAX_QUERY, GraphQuery, Results, read_request, results, write_answer
from .text import read_relations, write_relations
from .turtle import write_turtle

TURTLE = "text/turtle"
JSON_LD = "application/ld+json"
MAX_TEXT = 1_000_000

FIELDS = [
    SettingField(
        id="base",
        labels={"en": "Base address of items", "de": "Basisadresse der Einträge"},
        help={
            "en": "The address of this installation, such as https://library.example.org. Items then have the address https://library.example.org/id/library/key. Do not change it after the first export, because others may have stored these addresses.",
            "de": "Die Adresse dieser Installation, etwa https://library.example.org. Einträge haben dann die Adresse https://library.example.org/id/bibliothek/schlüssel. Ändern Sie sie nach dem ersten Export nicht mehr, weil andere diese Adressen gespeichert haben können.",
        },
    ),
    SettingField(
        id="qualifiers",
        labels={"en": "Details of relations in Turtle", "de": "Angaben zu Beziehungen in Turtle"},
        kind="choice",
        default="rdf12",
        options=[
            SettingOption(value="rdf12", labels={"en": "Short form of RDF 1.2", "de": "Kurzform von RDF 1.2"}),
            SettingOption(
                value="rdf11",
                labels={"en": "rdf:Statement, for all programs", "de": "rdf:Statement, für alle Programme"},
            ),
        ],
        help={
            "en": "Such as the period of a relation or a page. Many programs cannot read the short form yet. JSON-LD always contains rdf:Statement.",
            "de": "Etwa der Zeitraum einer Beziehung oder eine Seite. Viele Programme können die Kurzform noch nicht lesen. JSON-LD enthält immer rdf:Statement.",
        },
    ),
    SettingField(
        id="vocabularies",
        labels={"en": "Further vocabularies (Turtle)", "de": "Weitere Vokabulare (Turtle)"},
        kind="long",
        help={
            "en": "Paste an ontology in Turtle, and its properties can be chosen as kinds of relations. For the short form alone, one line is enough: @prefix foaf: <http://xmlns.com/foaf/0.1/> .",
            "de": "Fügen Sie eine Ontologie in Turtle ein, dann stehen ihre Eigenschaften als Arten von Beziehungen zur Auswahl. Nur für die Kurzform genügt eine Zeile: @prefix foaf: <http://xmlns.com/foaf/0.1/> .",
        },
    ),
]


class RelationsText(BaseModel):
    """The relations of an item as text."""

    text: str = Field(max_length=MAX_TEXT)


class WrittenRelations(RelationsText):
    """The relations together with the text about them."""

    statements: list[Statement]


class Graph(FileFormat):
    """A format for triples. They can only be written."""

    can_read = False

    def __init__(
        self,
        id: str,
        label: str,
        extension: str,
        media_type: str,
        write: Callable[[Sequence[Item], Schema, str], str],
    ):
        self.id = id
        self.label = label
        self.extensions = (extension,)
        self.media_type = media_type
        self._write = write

    def write(self, items: Sequence[Item], schema: Schema, notes: Mapping[str, Sequence[str]], library: str) -> str:
        """Notes are left out, because they are not meant for others."""
        return self._write(items, schema, library)


class Plugin(BasePlugin, FileFormats, Vocabularies):
    """The server side of the plugin."""

    @provides(PluginSettings)
    def settings(self) -> PluginSettings:
        """The base address and more vocabularies."""
        self._settings = PluginSettings(
            self.context.plugin_id, self.context.settings, FIELDS, validate=self._check_settings
        )
        self._read: tuple[str, list[Vocabulary]] = ("", [])
        return self._settings

    @provides(FileFormats)
    def file_formats(self) -> FileFormats:
        """They appear in the menu for the export."""
        return self

    def formats(self) -> Sequence[FileFormat]:
        """Turtle for people, JSON-LD for programs."""
        return (
            Graph("turtle", "RDF (Turtle)", ".ttl", TURTLE, self._turtle),
            Graph("jsonld", "RDF (JSON-LD)", ".jsonld", JSON_LD, self._json_ld),
        )

    @provides(Vocabularies)
    def more_vocabularies(self) -> Vocabularies:
        """Those that an administrator has added."""
        return self

    def vocabularies(self) -> Sequence[Vocabulary]:
        """Read again only if the setting has changed."""
        text = self._settings.text("vocabularies")
        if self._read[0] != text:
            self._read = (text, read_vocabularies(text))
        return self._read[1]

    # Addresses

    @get("/id/{library_id}/{key}", Permission.PUBLIC, at_root=True, status_code=303, response_class=Response)
    def find_item(self, library_id: str, key: str, accept: Annotated[str, Header()] = "") -> Response:
        """The permanent address of an item. It leads to the page or to the triples, and those check the rights.

        The answer is the same whether the item exists or not.
        """
        wanted = _format_for(accept)
        # Relative, because the application can be below a path that only the web server before it knows
        path = f"../../api/v1/plugins/graph/libraries/{_quoted(library_id)}/items/{_quoted(key)}?format={wanted}"
        page = f"../../#id={_quoted(library_id)}/{_quoted(key)}"
        return Response(status_code=303, headers={"Location": path if wanted else page, "Vary": "Accept"})

    @get("/libraries/{library}/items/{key}", Permission.VISIT, response_class=Response)
    def describe_item(
        self, library: str, key: str, user: CurrentUser, format: Literal["turtle", "jsonld"] = "turtle"
    ) -> Response:
        """The triples of one item."""
        content = self.context.service(LibraryStore).open(library, user)
        items = content.get([key])
        if not items:
            raise NotFound("This item does not exist any more")
        [used] = [each for each in self.formats() if each.id == format]
        return Response(used.write(items, content.schema, {}, library), media_type=used.media_type)

    # Relations as text

    @get("/libraries/{library}/items/{key}/relations", Permission.VIEW)
    def write_text(self, library: str, key: str, user: CurrentUser) -> WrittenRelations:
        """The relations of an item as Turtle."""
        items = self.context.service(LibraryStore).open(library, user).get([key])
        if not items:
            raise NotFound("This item does not exist any more")
        text = write_relations(items[0], library, self._prefixes())
        return WrittenRelations(text=text, statements=items[0].statements)

    @post("/libraries/{library}/items/{key}/relations", Permission.VIEW)
    def read_text(self, library: str, key: str, relations: RelationsText, user: CurrentUser) -> list[Statement]:
        """Check a text and return its statements. Nothing is stored."""
        return read_relations(relations.text, key, library, self._prefixes(), self._known_addresses(user))

    # Queries

    @on_start
    def prepare_queries(self) -> None:
        """The graphs are built when somebody asks something."""
        self._copies = Copies(
            lambda: self.context.service(LibraryStore),
            lambda: self.context.services(Authorities),
            lambda library: Addresses(library, self._base(), self._prefix_of),
            self.context.private_predicates,
            lambda: Directory(self.context, self._settings.text("base").rstrip("/")),
        )
        self.context.on_stop(self._copies.close)

    @on(NamesChanged)
    def renew_names(self, event: NamesChanged) -> None:
        """Entries have other names or other identifiers for the same."""
        self._copies.renew_names(event.pids)

    @on(LibraryRestored)
    def forget_restored(self, event: LibraryRestored) -> None:
        """Changes since the last query do not lead to the older content."""
        self._copies.forget(event.library)

    @on(ContributionsDeleted)
    def forget_contributions(self, event: ContributionsDeleted) -> None:
        """Nobody has changed the items, so their versions are the same."""
        self._copies.forget_all()

    @on(LibraryDeleted)
    def forget_deleted(self, event: LibraryDeleted) -> None:
        """A new library can have the same ID."""
        self._copies.forget(event.library)

    @post("/queries")
    def query(self, query: GraphQuery, user: CurrentUser) -> Results:
        """Ask the graph of one or several libraries something, in SPARQL."""
        known = self._known_addresses(user)
        answer = self._ask(query, user, labels=True)
        return results(answer, self._prefixes(), lambda iri: item_at(iri, "", known))

    @get("/sparql", response_class=Response)
    async def get_sparql(self, request: Request, user: CurrentUser) -> Response:
        """The same for programs, with the SPARQL protocol. The parameter `library` names the libraries, and
        managers can add `private=true` to find private statements too."""
        return await self._answer_program(request, user)

    @post("/sparql", response_class=Response)
    async def post_sparql(self, request: Request, user: CurrentUser) -> Response:
        """The same for long queries. The body is the query, or a form with the parameters."""
        return await self._answer_program(request, user)

    async def _answer_program(self, request: Request, user: User) -> Response:
        body = bytearray()
        async for part in request.stream():
            body += part
            if len(body) > 4 * MAX_QUERY:
                raise InvalidRequest("The query is too long")
        parameters = {name: request.query_params.getlist(name) for name in request.query_params}
        media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
        query = read_request(parameters, media_type if request.method == "POST" else "", bytes(body))
        answer = await run_in_threadpool(self._ask, query, user, labels=False)
        content, used = write_answer(answer, request.headers.get("accept", ""), self._prefixes())
        # Nothing in the formats can tell that something is missing
        return Response(content, media_type=used, headers={"X-Results-Cut": "true"} if answer.cut else None)

    def _ask(self, query: GraphQuery, user: User, *, labels: bool) -> Answer:
        allowed = {access.id: access.right for access in self.context.access.libraries(user)}
        wanted = list(dict.fromkeys(query.libraries))
        if not allowed.keys() >= set(wanted):
            raise NotFound("There is no such library")
        managed = [each for each in wanted if user.is_admin or allowed[each] >= Right.MANAGE]
        if query.private and not managed:
            raise Forbidden("Only managers of a library and administrators can query its private data")
        private = managed if query.private else []
        return self._copies.query(wanted, query.text, self._prefixes(), labels=labels, private=private)

    # Writing

    def _facts(self, items: Sequence[Item], schema: Schema, library: str) -> list[Fact]:
        addresses = Addresses(library, self._base(), self._prefix_of)
        return list(describe(self.context.private_predicates().hide(items), schema, addresses))

    def _turtle(self, items: Sequence[Item], schema: Schema, library: str) -> str:
        facts = self._facts(items, schema, library)
        is_short = self._settings.text("qualifiers") == "rdf12"
        return write_turtle(facts if is_short else without_qualifiers(facts), self._prefixes())

    def _json_ld(self, items: Sequence[Item], schema: Schema, library: str) -> str:
        data = serialize(triples(self._facts(items, schema, library)), format=RdfFormat.JSON_LD)
        assert data is not None
        return data.decode()

    def _prefixes(self) -> dict[str, str]:
        """Those that we use ourselves have priority."""
        others = [each for plugin in self.context.services(Vocabularies) for each in plugin.vocabularies()]
        return {**{each.prefix: each.namespace for each in others}, **PREFIXES}

    def _known_addresses(self, user: User) -> dict[str, str | None]:
        """What the addresses of items begin with, see `item_at`."""
        known: dict[str, str | None] = {self._base(): None}
        for access in self.context.access.libraries(user):
            prefix = self._prefix_of(access.id)
            if prefix:
                known[prefix] = access.id
        return known

    def _base(self) -> str:
        base = self._settings.text("base").rstrip("/")
        return f"{base}/id/" if base else ""

    def _prefix_of(self, library: str) -> str | None:
        found = (each.prefix(library) for each in self.context.services(ItemAddresses))
        return next((prefix for prefix in found if prefix), None)

    @staticmethod
    def _check_settings(values: Mapping[str, JsonValue]) -> None:
        base = str(values["base"]).strip()
        allowed = base.startswith(("https://", "http://")) and not any(mark in base for mark in ' <>"{}|\\^`?#')
        if base and not (allowed and base.partition("://")[2].strip("/")):
            raise InvalidRequest("The base address starts with https:// and contains neither '?' nor '#'")
        read_vocabularies(str(values["vocabularies"]))


def _format_for(accept: str) -> str:
    """The format that a program asks for, or an empty text for a browser. The first one that is known is used."""
    for part in accept.split(","):
        media_type = part.partition(";")[0].strip().lower()
        if media_type in ("text/html", "application/xhtml+xml"):
            return ""
        if media_type in (TURTLE, JSON_LD):
            return "turtle" if media_type == TURTLE else "jsonld"
    return ""


def _quoted(part: str) -> str:
    """A part of a path. Nobody can lead to another place with it."""
    if not all(character.isascii() and (character.isalnum() or character in "_-") for character in part):
        raise NotFound("There is no such item")
    return part
