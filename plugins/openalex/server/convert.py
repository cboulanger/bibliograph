"""Turns works as OpenAlex describes them into items."""

from bibliograph.plugin_api import Answer, Creator, ItemChange, doi_of, issn_pid, orcid_pid, split_name

TYPES = {
    "article": "journalArticle",
    "book": "book",
    "book-chapter": "bookSection",
    "dataset": "dataset",
    "dissertation": "thesis",
    "editorial": "journalArticle",
    "erratum": "journalArticle",
    "letter": "journalArticle",
    "peer-review": "document",
    "preprint": "preprint",
    "reference-entry": "encyclopediaArticle",
    "report": "report",
    "retraction": "journalArticle",
    "review": "journalArticle",
    "software": "computerProgram",
    "standard": "standard",
}
OTHER = "document"
MAX_WORDS = 20_000


class Author(Answer):
    """The person to whom OpenAlex has assigned the work."""

    display_name: str = ""
    orcid: str = ""


class Authorship(Answer):
    """An author of a work."""

    author: Author = Author()
    raw_author_name: str = ""
    """As printed"""


class Source(Answer):
    """A journal, a book series, a conference or a repository."""

    display_name: str = ""
    issn_l: str = ""
    issn: list[str] = []
    host_organization_name: str = ""
    type: str = ""


class Location(Answer):
    """Where a work was published."""

    source: Source | None = None
    landing_page_url: str = ""


class Biblio(Answer):
    """Where a work is in a journal."""

    volume: str = ""
    issue: str = ""
    first_page: str = ""
    last_page: str = ""


class Work(Answer):
    """A publication, reduced to what we use."""

    id: str
    type: str = "other"
    doi: str = ""
    display_name: str = ""
    publication_year: int | None = None
    publication_date: str = ""
    language: str = ""
    authorships: list[Authorship] = []
    primary_location: Location | None = None
    biblio: Biblio = Biblio()
    abstract_inverted_index: dict[str, list[int]] = {}


def convert(work: Work) -> ItemChange:
    """An item with the names as printed. The ORCID iDs are those of the persons whom OpenAlex has recognized."""
    location = work.primary_location or Location()
    source = location.source or Source()
    is_repository = source.type == "repository"
    kind = TYPES.get(work.type, OTHER)
    if kind == "journalArticle" and source.type == "conference":
        kind = "conferencePaper"
    elif kind == "journalArticle" and is_repository:
        kind = "preprint"
    year = str(work.publication_year or "")
    fields = {
        "title": work.display_name,
        "date": year if work.publication_date.endswith("-01-01") else work.publication_date or year,
        "volume": work.biblio.volume,
        "issue": work.biblio.issue,
        "pages": "–".join(dict.fromkeys(filter(None, [work.biblio.first_page, work.biblio.last_page]))),
        "DOI": doi_of(work.doi) or "",
        "language": work.language,
        "abstractNote": _abstract(work.abstract_inverted_index),
    }
    if not work.doi:
        fields["url"] = location.landing_page_url
    pids: dict[str, list[str]] = {}
    if kind == "preprint":
        fields["repository"] = source.display_name
    elif not is_repository:
        if kind == "book":
            fields["series"] = source.display_name if source.type == "book series" else ""
        else:
            fields["publicationTitle"] = source.display_name
        fields["ISSN"] = source.issn_l or ", ".join(source.issn)
        if kind != "journalArticle":
            fields["publisher"] = source.host_organization_name
        journal = issn_pid(source.issn_l)
        if kind == "journalArticle" and journal and source.display_name:
            pids["publicationTitle"] = [journal]
    return ItemChange(
        type=kind,
        fields={name: text for name, text in fields.items() if text},
        pids=pids,
        creators=[creator for authorship in work.authorships if (creator := _creator(authorship)) is not None],
    )


def _creator(authorship: Authorship) -> Creator | None:
    name = authorship.raw_author_name or authorship.author.display_name
    if not name.strip():
        return None
    family, given = split_name(name)
    pid = orcid_pid(authorship.author.orcid)
    return Creator(role="author", family=family, given=given, pids=[pid] if pid else [])


def _abstract(index: dict[str, list[int]]) -> str:
    """The text. OpenAlex supplies a list of positions for each word."""
    words = sorted((place, word) for word, places in index.items() for place in places)
    return " ".join(word for _, word in words[:MAX_WORDS])
