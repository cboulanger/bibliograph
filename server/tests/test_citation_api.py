import pytest
from bibliograph.citation_api import WorkId, work_address, work_id, work_ids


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
    ],
)
def test_identifiers_are_written_in_one_way(kind: WorkId, text: str, expected: str | None) -> None:
    assert work_id(kind, text) == expected


def test_order_and_address() -> None:
    assert work_ids(["wikidata:Q1", None, "pmid:2", "doi:10.1/x", "pmid:2"]) == ["doi:10.1/x", "pmid:2", "wikidata:Q1"]
    # Characters that an address must not contain
    assert work_address("doi:10.1002/(sici)1<1::aid>3.0;2-#") == "https://doi.org/10.1002/(sici)1%3C1::aid%3E3.0;2-%23"
