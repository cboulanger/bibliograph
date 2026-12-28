import pytest
from reference_matching import Index, Work, comparable

BOOK = Work(("doi:10.1000/x", "isbn:9783161484100"), "Law & Society: A Reader", "Müller", "1999")


@pytest.fixture
def index() -> Index:
    index = Index()
    index.put("A", BOOK)
    return index


def test_texts_are_compared_without_details() -> None:
    assert comparable("Über  “Größe”, é!") == "uebergroessee"
    assert comparable("u\u0308ber") == comparable("Über")
    assert comparable("Право") == "право"


def test_the_same_identifier(index: Index) -> None:
    index.put("B", Work(("isbn:9783161484100",)))
    assert index.same(Work(("pmid:1", "isbn:9783161484100"))) == "A", "The first one"
    assert index.same(Work(("pmid:1",))) is None
    assert index.same(Work()) is None


@pytest.mark.parametrize(
    ("work", "is_similar"),
    [
        (Work((), "Law & society", "Mueller", "1999"), True),
        (Work((), "LAW & SOCIETY. A Reader", "Müller", "1999"), True),
        (Work((), "Law & Society: Another Subtitle", "Müller", "1999"), False),
        (Work((), "Law & Society", "Müller", "2000"), False),
        (Work((), "Law & Society", "Miller", "1999"), False),
        (Work((), "", "Müller", "1999"), False),
        (Work((), "Law & Society", "Müller", ""), False),
        (Work(("doi:10.1000/other",), "Law & Society", "Müller", "1999"), False),
        (Work(("pmid:1",), "Law & Society", "Müller", "1999"), True),
    ],
)
def test_similar_publications(index: Index, work: Work, is_similar: bool) -> None:
    assert index.similar(work) == ("A" if is_similar else None)


def test_publications_that_are_known_to_be_different(index: Index) -> None:
    index.put("B", Work((), "Law & Society", "Müller", "1999"))
    wanted = Work((), "Law & Society", "Müller", "1999")
    assert index.similar(wanted, but_not=["A"]) == "B"
    assert index.similar(wanted, but_not=["A", "B"]) is None


def test_change_and_remove(index: Index) -> None:
    index.put("A", Work(("doi:10.1000/y",), "New title", "Müller", "1999"))
    assert index.same(BOOK) is None and index.similar(BOOK) is None
    assert index.same(Work(("doi:10.1000/y",))) == "A"
    index.remove("A")
    index.remove("A")
    assert index.same(Work(("doi:10.1000/y",))) is None and len(index) == 0


def test_long_titles_take_no_time() -> None:
    index = Index()
    index.put("A", Work((), ": . - " * 200_000, "Müller", "1999"))
    assert index.similar(Work((), "x", "Müller", "1999")) is None
