import time

import pytest
from reference_matching import Index, Match, Reason, Work, comparable, main_title, match, without_tags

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


@pytest.mark.parametrize(
    ("title", "main"),
    [
        ("Law and Society: A Reader", "Law and Society"),
        ("Wirtschaft und Gesellschaft. Grundriss der Soziologie", "Wirtschaft und Gesellschaft"),
        ("What is Law? An Introduction", "What is Law"),
        ("Dr. Strangelove. A Film", "Dr. Strangelove"),
        ("Kritik und Krise , ein Beitrag", "Kritik und Krise"),
        ("Law, Culture and Society", "Law, Culture and Society"),
        ("Zu Art. 5 GG", "Zu Art. 5 GG"),
        (" Law ", "Law"),
        ("", ""),
    ],
)
def test_main_title(title: str, main: str) -> None:
    assert main_title(title) == main


WANTED = Work((), "Law & Society: A Reader", "Müller", "1999")


@pytest.mark.parametrize(
    ("wanted", "found", "expected"),
    [
        # Books
        (WANTED, Work((), "Law and society", "Mueller", "1999"), Match.NONE),
        (WANTED, Work((), "Law & Society", "Mueller", "1999"), Match.CERTAIN),
        (WANTED, Work((), "Law & Society", "Müller", "2005"), Match.OTHER_EDITION),
        (WANTED, Work((), "Law & Society", "Müller"), Match.PROBABLE),
        (WANTED, Work((), "Law & Society", "Miller", "1999"), Match.NONE),
        (WANTED, Work((), "Law & Society", "", "1999"), Match.NONE),
        (WANTED, Work((), "", "Müller", "1999"), Match.NONE),
        (Work(), Work(), Match.NONE),
        # A review with the name of the author
        (WANTED, Work((), "Law & Society", "Müller", "1999", is_part=True, container="Journal"), Match.PROBABLE),
        # Identifiers
        (BOOK, Work(("doi:10.1000/x",), "Law & Society", "Other", "2000"), Match.CERTAIN),
        (BOOK, Work(("doi:10.1000/x",), "Something else", "Müller", "1999"), Match.PROBABLE),
        (BOOK, Work(("isbn:9783161484100",), "Law & Society", "Müller", "1999"), Match.CERTAIN),
        (BOOK, Work(("isbn:9783161484100",), "Law & Society", "Müller", "2004"), Match.OTHER_EDITION),
        (BOOK, Work(("doi:10.1000/other",), "Law & Society", "Müller", "1999"), Match.PROBABLE),
        (Work(("doi:10.1000/x",)), BOOK, Match.CERTAIN),
    ],
)
def test_match(wanted: Work, found: Work, expected: Match) -> None:
    assert match(wanted, [found]) == [expected]


def test_match_parts() -> None:
    def part(container: str = "", volume: str = "", first_page: str = "") -> Work:
        return Work((), "On Law", "Müller", "1999", True, container, volume, first_page)

    wanted = part("Law Review", "12", "3")
    assert match(wanted, [part("Law review")]) == [Match.CERTAIN]
    assert match(wanted, [part("L. Rev.", "12", "3")]) == [Match.CERTAIN]
    assert match(wanted, [part("L. Rev.", "12", "4")]) == [Match.PROBABLE]
    assert match(part(), [part()]) == [Match.PROBABLE]
    # Another one with the same title makes no difference if it has appeared elsewhere
    assert match(wanted, [part("Other"), part("Law Review")]) == [Match.PROBABLE, Match.CERTAIN]


@pytest.mark.parametrize(
    ("one", "other", "is_same"),
    [
        ("105 Energy Policy", "Energy Policy", True),
        (") 107 Energy Policy", "Energy Policy", True),
        ("History of the Family", "The History of the Family", True),
        ("Small Wars & Insurgencies", "Small Wars and Insurgencies", True),
        ("12", "12", False),
        ("Energy Policy", "Energy Law", False),
    ],
)
def test_names_of_journals(one: str, other: str, is_same: bool) -> None:
    works = [Work((), "On Law", "Müller", "1999", True, name) for name in (one, other)]
    assert match(works[0], works[1:]) == [Match.CERTAIN if is_same else Match.PROBABLE]


def test_articles_that_were_online_before_their_issue() -> None:
    def article(title: str, year: str, volume: str = "", container: str = "Law Review") -> Work:
        return Work((), title, "Müller", year, True, container, volume)

    title = "The concept of law across the disciplines"
    wanted = article(title, "2016", "11")
    assert match(wanted, [article(title, "2015")]) == [Match.CERTAIN]
    assert match(wanted, [article(title, "2014")]) == [Match.OTHER_EDITION]
    assert match(wanted, [article(title, "2015", "10")]) == [Match.OTHER_EDITION]
    assert match(wanted, [article(title, "2015", container="Other")]) == [Match.OTHER_EDITION]
    # A journal can have one in each year
    assert match(article("Editorial", "2016"), [article("Editorial", "2015")]) == [Match.OTHER_EDITION]


def test_only_one_record_is_certain() -> None:
    same, other = Work((), "Law & Society", "Müller", "1999"), Work((), "Other", "Müller", "1999")
    assert match(WANTED, [other, same]) == [Match.NONE, Match.CERTAIN]
    assert match(WANTED, [same, same]) == [Match.PROBABLE, Match.PROBABLE]
    assert match(WANTED, [same], is_complete=False) == [Match.PROBABLE]
    assert match(BOOK, [BOOK], is_complete=False) == [Match.CERTAIN]


def test_main_titles_of_long_texts_take_no_time() -> None:
    start = time.monotonic()
    assert main_title("a. " * 100_000 + "x")
    assert time.monotonic() - start < 2


def test_same_can_leave_out_publications() -> None:
    index = Index()
    work = Work(ids=("doi:10.1000/x",))
    index.put("A", work)
    assert index.same(work, but_not=["A"]) is None
    index.put("B", work)
    assert index.same(work, but_not=["A"]) == "B"


def article(container: str = "", volume: str = "", first_page: str = "") -> Work:
    return Work((), "On Law", "Müller", "1999", True, container, volume, first_page)


@pytest.mark.parametrize(
    ("one", "other", "expected"),
    [
        (
            BOOK,
            Work(("isbn:9783161484100",), "Law & Society", "Müller", "2004"),
            (Match.CERTAIN, Reason.IDENTIFIER, "isbn"),
        ),
        (BOOK, Work(("doi:10.1000/x",), "Something else"), (Match.PROBABLE, Reason.OTHER_TITLE, "doi")),
        (BOOK, Work(("doi:10.1000/x",)), (Match.PROBABLE, Reason.OTHER_TITLE, "doi")),
        (WANTED, Work((), "<i>Law</i> & Society", "Mueller", "1999"), (Match.CERTAIN, Reason.TITLE, "")),
        (BOOK, Work(("isbn:1",), "Law & Society", "Müller", "1999"), (Match.PROBABLE, Reason.OTHER_IDENTIFIER, "isbn")),
        (WANTED, Work((), "Law & Society", "Müller"), (Match.PROBABLE, Reason.NO_YEAR, "")),
        (WANTED, Work((), "Law & Society", "Müller", "2005"), (Match.OTHER_EDITION, Reason.OTHER_YEAR, "")),
        (WANTED, Work((), "Law & Society", "Miller", "1999"), None),
        (article("Law Review"), article("Law review"), (Match.CERTAIN, Reason.TITLE, "")),
        (article("Law Review"), article("Other"), (Match.PROBABLE, Reason.OTHER_PLACE, "")),
        (article(), article(), (Match.PROBABLE, Reason.OTHER_PLACE, "")),
        (Work(), Work(), None),
    ],
)
def test_all_matches(one: Work, other: Work, expected: tuple[Match, Reason, str] | None) -> None:
    for wanted, known in ((one, other), (other, one)):
        index = Index()
        index.put("A", known)
        found = [(each.match, each.reason, each.kind) for each in index.matches(wanted)]
        assert found == ([expected] if expected else [])


@pytest.mark.parametrize(
    ("one", "other", "is_almost"),
    [
        ("Rechtssoziologie", "Rechtsoziologie", True),
        ("Rechtssoziologie", "Rechtsoziologie: Eine Einführung", True),
        ("Handbuch der Soziologie, Band 1", "Handbuch der Soziologie, Band 2", False),
        ("Handbuch der Soziologie II", "Handbuch der Soziologie III", False),
        ("Annual report 1998/99", "Annual report 1999/99", False),
        ("Law", "Laws", False),
        ("Law and society", "Law and economics", False),
    ],
)
def test_typing_errors(one: str, other: str, is_almost: bool) -> None:
    def found(title: str, wanted: str, year: str, *ids: str) -> list[Reason]:
        index = Index()
        index.put("A", Work(("doi:10.1000/x",), title, "Luhmann", "1972"))
        return [each.reason for each in index.matches(Work(ids, wanted, "Luhmann", year))]

    expected = [Reason.ALMOST_SAME_TITLE] if is_almost else []
    assert found(one, other, "1972") == found(other, one, "1972") == found(one, other, "1973") == expected
    assert found(one, other, "1974") == found(one, other, "") == []
    assert found(one, other, "1972", "doi:10.1000/y") == [], "Two articles with similar titles"


def test_order_of_all_matches() -> None:
    index = Index()
    index.put("EDITION", Work((), "Law & Society", "Müller", "2005"))
    index.put("POSSIBLE", Work((), "Law & Society", "Müller"))
    index.put("B", WANTED)
    index.put("A", WANTED)
    assert [each.key for each in index.matches(WANTED)] == ["B", "A", "POSSIBLE", "EDITION"]
    assert [each.key for each in index.matches(WANTED, but_not=["B", "UNKNOWN"])] == ["A", "POSSIBLE", "EDITION"]


def test_duplicates_in_an_index() -> None:
    index = Index()
    for key, title in (("A", "Law and Society"), ("B", "Law and Socety"), ("C", "Something else")):
        index.put(key, Work(title=title, author="Müller", year="1999"))
    assert [each.key for each in index.duplicates("A")] == ["B"]
    assert [each.key for each in index.duplicates("B")] == ["A"]
    assert index.duplicates("C") == index.duplicates("UNKNOWN") == []


def test_all_matches_of_long_titles_take_no_time() -> None:
    index = Index()
    for number in range(200):
        index.put(str(number), Work((), "ab" * 100_000 + "c" * number, "Müller", "1999"))
    start = time.monotonic()
    assert index.matches(Work((), "ba" * 100_000, "Müller", "1999")) == []
    assert time.monotonic() - start < 2


def test_tags_in_titles() -> None:
    assert without_tags("<i>Homo</i> <sub>2</sub> a < b") == "Homo 2 a < b"
