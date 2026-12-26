"""Statements as N-Triples."""

from bibliograph.plugin_api import ObjectKind, Statement, parse_line, read_ntriples, write_ntriples

ITEM = "http://example.org/items/A"
CITES = "http://purl.org/spar/cito/cites"
PAGES = "http://purl.org/ontology/bibo/pages"


def address(item: str) -> str:
    return f"http://example.org/items/{item}"


def item_at(iri: str) -> str | None:
    key = iri.removeprefix("http://example.org/items/")
    return key if key != iri else None


def text(value: str, **more: object) -> Statement:
    return Statement.model_validate({"predicate": PAGES, "kind": "text", "object": value, **more})


def test_there_and_back() -> None:
    page = {"predicate": PAGES, "kind": "text", "object": "4"}
    cited = {"predicate": CITES, "kind": "item", "object": "B"}
    statements = [
        text('Two\nlines, "quotes" and \\ <b>\u2028'),
        text("deutsch", language="de"),
        text("1990", datatype="http://www.w3.org/2001/XMLSchema#gYear"),
        Statement.model_validate({**cited, "id": "urn:uuid:1", "qualifiers": [page, {**cited, "object": "C"}]}),
        Statement.model_validate({**cited, "id": "urn:uuid:2", "qualifiers": [page]}),
        Statement.model_validate({**cited, "subject": "http://example.org/ü", "kind": "iri", "object": "urn:x:1"}),
    ]
    lines = [line for each in statements for line in write_ntriples(each, ITEM, address)]
    assert not any("\n" in line for line in lines)
    read = read_ntriples(lines, ITEM.__eq__, item_at)
    assert (read.statements, read.unknown) == (statements, [])


def test_lines_that_are_something_else() -> None:
    known = f"<{ITEM}> <{CITES}> <urn:x:1> ."
    unknown = [
        "Somebody has written this",
        f"<{ITEM}> <{CITES}> _:b .",
        f'<{ITEM}> <{CITES}> "" .',
        f"<{ITEM}> <{CITES}> <urn:x:1> . <{ITEM}> <{CITES}> <urn:x:2> .",
        f"<{ITEM}> <{CITES}",
    ]
    read = read_ntriples(["# comment", "", known, *unknown, known], ITEM.__eq__, item_at)
    assert [each.object for each in read.statements] == ["urn:x:1"]
    assert sorted(read.unknown) == sorted(unknown)
    assert all(parse_line(line) is None for line in unknown[:2])


def test_addresses_with_other_characters() -> None:
    statement = Statement(predicate=CITES, kind=ObjectKind.IRI, object="http://example.org/%zz?a[1]=%20")
    [line] = write_ntriples(statement, ITEM, address)
    assert parse_line(line)
