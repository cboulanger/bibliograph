import time
from xml.etree import ElementTree

import pytest
from sru_marc import Index, NoSruServer, Record, Schema, Sru, SruError, all_words, explain
from sru_marc.testing import answer, explanation, field, index, schema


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
        ("<html/>", "web page"),
        ("<r/>", "refused"),
        ('<r><diagnostic xmlns="x"><message>Unsupported index</message></diagnostic></r>', "Unsupported index"),
        # The German National Library has the reason in the details
        (
            '<r><diagnostic xmlns="x"><details>Unsupported index</details><message>XYZ</message></diagnostic></r>',
            "refused. Unsupported index: XYZ$",
        ),
        ("<r><diagnostic><details/><message>No\n reason</message></diagnostic></r>", "refused. No reason$"),
    ],
)
def test_other_answers(content: str, message: str) -> None:
    with pytest.raises(SruError, match=message):
        Sru(lambda parameters: content.encode(), "marcxml").search("x")


def test_queries_cannot_be_changed_by_the_text() -> None:
    assert all_words('a="{word}"', 'x" or b="*  - \\') == 'a="x" and a="or" and a="b="'
    assert all_words('a="{word}"', '"*') == ""
    # The Library of Congress refuses these even in quotes
    assert all_words('a="{word}"', "(x) y).") == 'a="x" and a="y"'


def test_only_the_first_words() -> None:
    assert all_words('a="{word}"', "x - y z", limit=2) == 'a="x" and a="y"'


def test_explain() -> None:
    asked: list[dict[str, str | int]] = []
    content = explanation(
        " Music\n Archive ",
        '<index search="false"><title>Hidden</title><map><name set="x">hidden</name></map></index>'
        '<index><title lang="en">Words</title><title lang="de" primary="true">Wörter</title>'
        '<map><name set="x">any</name></map><map><name set="cql">anywhere</name></map></index>'
        + index("title", "Title")
        + index("title", "Title")
        + "<index><map><name/></map></index>",
        schema("plain", "info:srw/schema/1/dc-v1.1", "Dublin Core")
        + schema("a")
        # As in Alma, with the address of the XML schema, and as in the register of SRU
        + schema("b", "http://www.loc.gov/standards/marcxml/schema/MARC21slim.xsd")
        + schema("c", "info:srw/schema/1/marcxml-v1.1")
        + schema("unimarcxml", "info:srw/schema/8/unimarcxml-v0.1")
        + '<schema identifier="x" location="http://www.loc.gov/standards/marcxml/schema/MARC21slim.xsd" name="d"/><schema/>',
    )

    def ask(parameters: dict[str, str | int]) -> bytes:
        asked.append(parameters)
        return content.encode()

    found = explain(ask)
    assert asked == [{"version": "1.1", "operation": "explain"}]
    assert found.title == "Music Archive"
    assert found.indexes == [
        Index("x.any", "Wörter", ("x.any", "cql.anywhere")),
        Index("title", "Title", ("title",)),
    ]
    assert found.schemas[0] == Schema("plain", "Dublin Core", False)
    assert [each.name for each in found.schemas if each.is_marc21] == ["a", "b", "c", "d"]


def test_servers_that_do_not_describe_themselves() -> None:
    assert explain(lambda parameters: explanation().encode()).title == ""
    for content in ("<!DOCTYPE html><p>Search<br>", '<html xmlns="http://www.w3.org/1999/xhtml"/>'):
        with pytest.raises(NoSruServer):
            explain(lambda parameters, content=content: content.encode())  # type: ignore[misc]
    with pytest.raises(SruError, match="describe") as caught:
        explain(lambda parameters: answer().encode())
    assert not isinstance(caught.value, NoSruServer)


def test_long_descriptions_take_no_long_time() -> None:
    content = explanation("a " * 500_000, "".join(index(f"x.{number}", "Title") for number in range(20_000)))
    start = time.monotonic()
    assert len(explain(lambda parameters: content.encode()).indexes) == 20_000
    assert time.monotonic() - start < 10


def test_servers_that_support_only_a_newer_version() -> None:
    asked: list[str | int] = []
    refusal = (
        "<r><diagnostic><uri>info:srw/diagnostic/1/5</uri><message>Version non supportée</message></diagnostic></r>"
    )
    title = field("245", _a="&lt;&lt;Le&gt;&gt; voyage")

    def ask(parameters: dict[str, str | int]) -> bytes:
        asked.append(parameters["version"])
        good = explanation("Mine") if parameters["operation"] == "explain" else answer(title)
        return (good if parameters["version"] == "1.2" else refusal).encode()

    assert explain(ask).title == "Mine"
    assert Sru(ask, "marcxml").search("x").records[0].text("245", "a") == "Le voyage"
    assert asked == ["1.1", "1.2"] * 2
    with pytest.raises(SruError, match="Version non"):
        Sru(lambda parameters: refusal.encode(), "marcxml").search("x")


def test_unimarc() -> None:
    def record(tag: str) -> Record:
        content = f'<m:datafield tag="{tag}" ind1=" " ind2=" "><m:subfield code="a">Titre</m:subfield></m:datafield>'
        return Record(ElementTree.fromstring(f'<m:record xmlns:m="info:lc/xmlns/marcxchange-v2">{content}</m:record>'))

    assert record("200").is_unimarc and record("200").text("200", "a") == "Titre"
    assert not record("245").is_unimarc
