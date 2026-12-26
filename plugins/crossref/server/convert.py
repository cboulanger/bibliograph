"""Turns publications as Crossref describes them into items."""

import html
from html.parser import HTMLParser

from bibliograph.plugin_api import Answer, Creator, ItemChange, issn_pid, orcid_pid
from pydantic import Field

TYPES = {
    "book": "book",
    "book-chapter": "bookSection",
    "book-part": "bookSection",
    "book-section": "bookSection",
    "book-series": "book",
    "book-set": "book",
    "book-track": "bookSection",
    "database": "dataset",
    "dataset": "dataset",
    "dissertation": "thesis",
    "edited-book": "book",
    "journal-article": "journalArticle",
    "monograph": "book",
    "posted-content": "preprint",
    "proceedings": "book",
    "proceedings-article": "conferencePaper",
    "reference-book": "book",
    "reference-entry": "encyclopediaArticle",
    "report": "report",
    "report-component": "report",
    "report-series": "report",
    "standard": "standard",
}
OTHER = "document"
ROLES = {"author": "author", "editor": "editor", "translator": "translator", "chair": "editor"}
# Zotero knows these few in titles
KEPT_TAGS = {"i": "i", "b": "b", "sub": "sub", "sup": "sup", "em": "i", "strong": "b", "italic": "i", "bold": "b"}


class Person(Answer):
    """A person, or an organisation, which has only a `name`."""

    family: str = ""
    given: str = ""
    suffix: str = ""
    name: str = ""
    ORCID: str = ""


class PartialDate(Answer):
    """Year, month and day, of which the last ones can be missing."""

    parts: list[list[int | None]] = Field(default=[], alias="date-parts")


class Event(Answer):
    """A conference."""

    name: str = ""
    location: str = ""


class Institution(Answer):
    """Where a thesis or report was written."""

    name: str = ""


class IssnOfType(Answer):
    """An ISSN of the printed or the electronic edition."""

    type: str = ""
    value: str = ""


class Work(Answer):
    """A publication, reduced to what we use."""

    DOI: str
    type: str = "other"
    title: list[str] = []
    subtitle: list[str] = []
    container: list[str] = Field(default=[], alias="container-title")
    short_container: list[str] = Field(default=[], alias="short-container-title")
    author: list[Person] = []
    editor: list[Person] = []
    translator: list[Person] = []
    chair: list[Person] = []
    issued: PartialDate = PartialDate()
    volume: str = ""
    issue: str = ""
    page: str = ""
    article_number: str = Field(default="", alias="article-number")
    publisher: str = ""
    place: str = Field(default="", alias="publisher-location")
    edition: str = Field(default="", alias="edition-number")
    ISSN: list[str] = []
    issn_type: list[IssnOfType] = Field(default=[], alias="issn-type")
    ISBN: list[str] = []
    abstract: str = ""
    language: str = ""
    event: Event | None = None
    institution: list[Institution] = []
    degree: list[str] = []
    group: str = Field(default="", alias="group-title")


def convert(work: Work) -> ItemChange:
    """An item with the names as Crossref has them, and with the identifiers that the publishers have supplied."""
    kind = TYPES.get(work.type, OTHER)
    issns = _issns(work)
    container = _plain(_first(work.container))
    fields = {
        "title": _title(work),
        "publicationTitle": container,
        "journalAbbreviation": _plain(_first(work.short_container)) if kind == "journalArticle" else "",
        "date": _date(work.issued),
        "volume": work.volume,
        "issue": work.issue,
        "pages": work.page or work.article_number,
        "publisher": work.publisher,
        "place": work.place,
        "edition": work.edition,
        "ISSN": ", ".join(issns),
        "ISBN": " ".join(isbn.rpartition("/")[2] for isbn in work.ISBN),
        "DOI": work.DOI,
        "abstractNote": plain_text(work.abstract, paragraphs=True),
        "language": work.language,
    }
    if kind == "journalArticle":
        # Zotero has fields for them, but nobody expects the publisher of a journal there
        fields["publisher"] = fields["place"] = ""
    elif kind == "thesis":
        fields["publisher"] = _institution(work) or work.publisher
        fields["thesisType"] = _first(work.degree)
    elif kind == "conferencePaper" and work.event:
        fields["conferenceName"] = _plain(work.event.name)
        fields["eventPlace"] = _plain(work.event.location)
    elif kind == "preprint":
        fields["repository"] = _institution(work) or work.group or work.publisher
        fields["publisher"] = ""
    elif kind == "report":
        fields["institution"] = _institution(work) or work.publisher
        fields["publisher"] = ""
    elif kind == "book" and container:
        fields["series"], fields["seriesNumber"] = container, work.volume
        fields["publicationTitle"] = fields["volume"] = ""

    pids: dict[str, list[str]] = {}
    journal = issn_pid(issns[0]) if issns else None
    if journal and container and kind == "journalArticle":
        pids["publicationTitle"] = [journal]
    creators = [
        creator
        for role in ROLES
        for person in getattr(work, role)
        if (creator := _creator(ROLES[role], person)) is not None
    ]
    return ItemChange(
        type=kind, fields={name: text for name, text in fields.items() if text}, pids=pids, creators=creators
    )


def _creator(role: str, person: Person) -> Creator | None:
    family, given = _plain(person.family), _plain(person.given)
    if person.suffix and given:
        given = f"{given}, {_plain(person.suffix)}"
    name = _plain(person.name)
    pid = orcid_pid(person.ORCID)
    pids = [pid] if pid else []
    if family:
        return Creator(role=role, family=family, given=given or None, pids=pids)
    return Creator(role=role, family=name or given, pids=pids) if name or given else None


def _title(work: Work) -> str:
    title, subtitle = plain_text(_first(work.title), keep_tags=True), plain_text(_first(work.subtitle), keep_tags=True)
    if not subtitle or subtitle.casefold() in title.casefold():
        return title
    return f"{title}{'' if title.endswith(('?', '!', ':')) else ':'} {subtitle}"


def _issns(work: Work) -> list[str]:
    """The ISSN of the printed edition first, because it identifies the journal in most catalogues."""
    printed = [entry.value for entry in work.issn_type if entry.type == "print"]
    return list(dict.fromkeys([*printed, *work.ISSN]))


def _institution(work: Work) -> str:
    return _plain(work.institution[0].name) if work.institution else ""


def _date(date: PartialDate) -> str:
    parts = [part for part in (date.parts[0] if date.parts else []) if part]
    return "-".join(f"{part:04}" if place == 0 else f"{part:02}" for place, part in enumerate(parts))


def _first(texts: list[str]) -> str:
    return texts[0] if texts else ""


def _plain(text: str) -> str:
    return plain_text(text)


class _Text(HTMLParser):
    """Collects the text of HTML or JATS."""

    def __init__(self, keep_tags: bool):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._keep_tags = keep_tags

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._add_tag(tag, "")

    def handle_endtag(self, tag: str) -> None:
        self._add_tag(tag, "/")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def _add_tag(self, tag: str, slash: str) -> None:
        name = tag.rpartition(":")[2]
        if name in ("p", "title", "sec", "br", "list-item"):
            self.parts.append("\n")
        elif self._keep_tags and name in KEPT_TAGS:
            self.parts.append(f"<{slash}{KEPT_TAGS[name]}>")


def plain_text(source: str, *, keep_tags: bool = False, paragraphs: bool = False) -> str:
    """The text of something with tags. Publishers also supply entities that were encoded twice.

    Args:
        source: HTML or JATS
        keep_tags: Keep the tags for italics and so on that Zotero knows in titles
        paragraphs: Start a new line for each paragraph. Otherwise, the text has only one line
    """
    parser = _Text(keep_tags)
    parser.feed(source)
    parser.close()
    text = html.unescape("".join(parser.parts))
    lines = [" ".join(line.split()) for line in (text.split("\n") if paragraphs else [text])]
    return "\n".join(line for line in lines if line)
