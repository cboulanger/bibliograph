import pytest
from sru_marc import Sru, SruError, all_words
from sru_marc.testing import answer, field


def test_search() -> None:
    asked: list[dict[str, str | int]] = []
    name = field("100", _a="Mu\u0308ller, Hans &#152;von&#156;", _4="aut", _42="edt")
    content = answer("<controlfield tag='001'> 12 </controlfield>" + name + field("400", _a="") * 2, "", total=30)

    def ask(parameters: dict[str, str | int]) -> bytes:
        asked.append(parameters)
        return content.encode()

    page = Sru(ask, "marcxml").search('PER="x"', start=11, limit=2)
    assert asked == [
        {
            "version": "1.1",
            "operation": "searchRetrieve",
            "query": 'PER="x"',
            "startRecord": 11,
            "maximumRecords": 2,
            "recordSchema": "marcxml",
        }
    ]
    first, empty = page.records
    assert (page.total, first.id, len(first), len(empty)) == (30, "12", 3, 0)
    assert first.text("100", "a") == "Müller, Hans von"
    assert first.texts("100", "4") == ["aut", "edt"]
    assert first.text("400", "a") == empty.text("100", "a") == ""


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("", "cannot be read"),
        ("Access denied", "cannot be read"),
        ("<html/>", "refused"),
        ('<r><diagnostic xmlns="x"><message>Unsupported index</message></diagnostic></r>', "Unsupported index"),
    ],
)
def test_other_answers(content: str, message: str) -> None:
    with pytest.raises(SruError, match=message):
        Sru(lambda parameters: content.encode(), "marcxml").search("x")


def test_queries_cannot_be_changed_by_the_text() -> None:
    assert all_words('a="{word}"', 'x" or b="*  - \\') == 'a="x" and a="or" and a="b="'
    assert all_words('a="{word}"', '"*') == ""
