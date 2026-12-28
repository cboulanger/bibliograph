"""The examples follow the code of GROBID that writes the TEI (`BiblioItem.toTEI`). The publications are invented."""

import pytest
from tei_references import NoTei, Person, Reference, parse, references

HEADER = """<teiHeader><fileDesc><sourceDesc><biblStruct><analytic><title level="a" type="main">The article itself</title>
</analytic></biblStruct></sourceDesc></fileDesc></teiHeader>"""


def read(*entries: str) -> list[Reference]:
    document = f"""<?xml version="1.0" encoding="UTF-8"?>
        <TEI xmlns="http://www.tei-c.org/ns/1.0">{HEADER}<text><front/><body/><back><div type="references">
        <listBibl>{"".join(entries)}</listBibl></div></back></text></TEI>"""
    return references(parse(document.encode()))


def test_journal_article() -> None:
    [reference] = read("""
        <biblStruct xml:id="b0" n="12">
            <analytic>
                <title level="a" type="main">Law in
                    Books &amp; Law in Action</title>
                <author><persName><forename type="first">Ann</forename><forename type="middle">M</forename>
                    <surname>Miller</surname></persName></author>
                <author><persName><surname>Smith</surname></persName></author>
                <idno type="DOI">10.5555/x</idno>
                <idno type="PMID">12345</idno>
                <ptr target="https://example.org/x" />
            </analytic>
            <monogr>
                <title level="j" type="abbrev">J. Law</title>
                <title level="j">Journal of Law</title>
                <idno type="ISSN">1234-5678</idno>
                <imprint>
                    <biblScope unit="volume">44</biblScope>
                    <biblScope unit="issue">2</biblScope>
                    <biblScope unit="page" from="12" to="36" />
                    <date type="published" when="1910-05">May 1910</date>
                </imprint>
            </monogr>
            <note type="raw_reference">Miller/Smith, Law in Books, J. Law 44 (1910), 12-36</note>
        </biblStruct>""")
    assert reference.type == "journalArticle"
    assert reference.fields == {
        "title": "Law in Books & Law in Action",
        "publicationTitle": "Journal of Law",
        "volume": "44",
        "issue": "2",
        "pages": "12-36",
        "date": "1910-05",
        "DOI": "10.5555/x",
        "ISSN": "1234-5678",
        "url": "https://example.org/x",
        "extra": "PMID: 12345",
    }
    assert reference.people == [Person("author", "Miller", "Ann M"), Person("author", "Smith")]
    assert reference.number == "12"
    assert reference.text.startswith("Miller/Smith")


def test_book_and_its_parts() -> None:
    imprint = "<imprint><publisher>Press</publisher><pubPlace>Berlin</pubPlace><date>1913</date></imprint>"
    book, section, paper = read(
        f"""<biblStruct><monogr><title level="m" type="main">A book</title>
            <author><persName><surname>Ehrlich</surname></persName></author>{imprint}</monogr></biblStruct>""",
        f"""<biblStruct><analytic><title level="a">A chapter</title></analytic><monogr><title level="m">A book</title>
            <title level="s">Studies</title><editor>Jane Roe</editor>{imprint}</monogr></biblStruct>""",
        """<biblStruct><analytic><title level="a">A talk</title></analytic><monogr><title level="m">Proceedings</title>
            <meeting>Conference on Law<address><settlement>Rome</settlement></address></meeting></monogr></biblStruct>""",
    )
    assert (book.type, book.fields["title"], book.people) == ("book", "A book", [Person("author", "Ehrlich")])
    assert (book.fields["publisher"], book.fields["place"], book.fields["date"]) == ("Press", "Berlin", "1913")
    assert (section.type, section.fields["publicationTitle"], section.fields["series"]) == (
        "bookSection",
        "A book",
        "Studies",
    )
    assert section.people == [Person("editor", "Jane Roe")]
    assert (paper.type, paper.fields["conferenceName"]) == ("conferencePaper", "Conference on Law")


def test_incomplete_references() -> None:
    short, same = read(
        """<biblStruct><monogr><title/><author><persName><surname>Weber</surname></persName></author><imprint/></monogr>
            <note type="raw_reference">Weber (Fn. 3)</note></biblStruct>""",
        """<biblStruct><monogr><imprint><biblScope unit="page">5</biblScope></imprint></monogr>
            <note type="raw_reference">Ebd., S. 5</note></biblStruct>""",
    )
    assert (short.type, short.fields["title"]) == ("document", "Weber (Fn. 3)")
    assert short.says_something
    assert not same.says_something


def test_other_documents() -> None:
    assert read() == []
    for content in (b"", b"no XML", b"<html/>"):
        with pytest.raises(NoTei):
            parse(content)
