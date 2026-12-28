import pytest
from bibliograph.citation_api import WorkId, ids_of, short_creators, work_address, work_id, work_ids
from bibliograph.library_api import SAME_RECORD, Item, ObjectKind, Schema, Statement


@pytest.mark.parametrize(
    ("kind", "text", "expected"),
    [
        (WorkId.DOI, "https://doi.org/10.1000/ABC", "doi:10.1000/abc"),
        (WorkId.DOI, "abc", None),
        (WorkId.PMID, " 0012 ", "pmid:12"),
        (WorkId.PMID, "PMC12", None),
        (WorkId.ISBN, "3-16-148410-X", "isbn:9783161484100"),
        (WorkId.ISBN, "978-3-16-148410-0", "isbn:9783161484100"),
        (WorkId.ISBN, "3-16", None),
        (WorkId.WIKIDATA, "http://www.wikidata.org/entity/q42", "wikidata:Q42"),
        (WorkId.WIKIDATA, "42", None),
        (WorkId.OPENALEX, "https://openalex.org/w42", "openalex:W42"),
        (WorkId.OPENALEX, "https://openalex.org/A42", None),
    ],
)
def test_identifiers_are_written_in_one_way(kind: WorkId, text: str, expected: str | None) -> None:
    assert work_id(kind, text) == expected


def test_order_and_address() -> None:
    assert work_ids(["wikidata:Q1", None, "pmid:2", "doi:10.1/x", "pmid:2"]) == ["doi:10.1/x", "pmid:2", "wikidata:Q1"]
    # Characters that an address must not contain
    assert work_address("doi:10.1002/(sici)1<1::aid>3.0;2-#") == "https://doi.org/10.1002/(sici)1%3C1::aid%3E3.0;2-%23"


def test_link_to_a_record_identifies_an_item() -> None:
    def link(predicate: str, address: str) -> Statement:
        return Statement(predicate=predicate, kind=ObjectKind.IRI, object=address)

    statements = [
        link(SAME_RECORD, "https://openalex.org/W42"),
        link(SAME_RECORD, "https://d-nb.info/W43"),
        link("http://purl.org/spar/cito/cites", "https://openalex.org/W44"),
    ]
    item = Item(key="A", version=1, type="book", statements=statements, created="", modified="")
    assert ids_of(item, Schema(types={}, fields={}, labels={})) == ["openalex:W42"]


def test_creators_in_one_line() -> None:
    assert short_creators(["Carberry", " ", "Doe"]) == "Carberry, Doe"
    assert short_creators(["A", "B", "C", "D"]) == "A, B, C et al."
