import time
from collections.abc import Callable
from pathlib import Path
from threading import Event

import pytest
from bibliograph.errors import ServiceUnavailable
from bibliograph.inference_api import LanguageModel
from bibliograph.testing import simple_pdf
from pydantic import JsonValue

from plugins.text_import.server.extractor import Printed, Reading
from plugins.text_import.server.reading import OVERLAP, PART, instructions, read, split, to_item

TYPES = ("book", "journalArticle", "document")
Entries = list[dict[str, JsonValue]]


class Model(LanguageModel):
    """Answers from a function."""

    label = "Test"
    reads_pdf = False

    def __init__(self, answer: Callable[[str], Entries]):
        self._answer = answer

    def ask(self, instructions: str, text: str, pdf: bytes | None = None) -> str:
        raise NotImplementedError

    def ask_for_list(self, instructions: str, text: str, pdf: bytes | None = None) -> Entries:
        return self._answer(text)


def letters(text: str) -> str:
    return "".join(filter(str.isalnum, text)).casefold()


def test_split() -> None:
    text = "\n".join(f"Reference {number}, " + "x" * 90 for number in range(300))
    parts = list(split(text))
    assert "".join(part for part, _ in parts) == text
    assert all(len(part) <= PART and part.endswith("\n") for part, _ in parts[:-1])
    assert [following for _, following in parts][:-1] == [
        text[end : end + OVERLAP]
        for end in (sum(len(part) for part, _ in parts[: number + 1]) for number in range(len(parts) - 1))
    ]
    assert list(split("short")) == [("short", "")]
    assert list(split(" \n ")) == []
    assert "".join(part for part, _ in split("x" * 20_000)) == "x" * 20_000
    started = time.monotonic()
    list(split(" " * 200_000))
    assert time.monotonic() - started < 1


def test_only_types_of_the_library_are_offered() -> None:
    assert '"book"' in instructions(TYPES)
    assert '"thesis"' not in instructions(TYPES)


def test_item() -> None:
    entry: dict[str, JsonValue] = {
        "type": "journalArticle",
        "title": " The  Force\nof Law ",
        "date": 1986,
        "volume": None,
        "creators": [
            {"role": "author", "family": "Bourdieu", "given": "Pierre"},
            {"role": "inventor", "family": "Hastings College"},
            {"role": "author"},
            "Somebody",
        ],
        "unknown": "x",
    }
    item = to_item(entry, TYPES, "")
    assert item is not None
    assert (item.type, item.fields) == ("journalArticle", {"title": "The Force of Law", "date": "1986"})
    assert [(each.role, each.family, each.given) for each in item.creators or []] == [
        ("author", "Bourdieu", "Pierre"),
        ("author", "Hastings College", None),
        ("author", "Somebody", None),
    ]
    assert to_item({"type": "book"}, TYPES, "") is None
    other = to_item({"type": "thesis", "title": "x"}, TYPES, "")
    assert other is not None and other.type == "document"


def test_identifiers_must_be_in_the_text() -> None:
    entry: dict[str, JsonValue] = {
        "title": "x",
        "DOI": "10.1000/abc-1",
        "ISBN": "978-3-16-148410-0",
        "url": "https://example.org/10",
    }
    source = letters("doi:10.1000/ab-\nc-1. ISBN 978 3 16 148410 0")
    item = to_item(entry, TYPES, source)
    assert item is not None and set(item.fields) == {"title", "DOI", "ISBN"}
    item = to_item(entry, TYPES, None)
    assert item is not None and set(item.fields) == {"title"}


def test_identifier_of_several_references_is_left_out() -> None:
    doi = "10.1000/abc"
    entries: Entries = [{"title": "One", "DOI": doi}, {"title": "Two", "DOI": f"https://doi.org/{doi}"}]
    found = read(Model(lambda text: entries), [(doi, "")], TYPES, lambda _: None, Event())
    assert [item.fields for item in found.items] == [{"title": "One"}, {"title": "Two"}]


def test_same_reference_appears_once() -> None:
    model = Model(lambda text: [{"type": "book", "title": "One"}, {"type": "book", "title": "One"}])
    done: list[int] = []
    found = read(model, [("a", "b"), ("b", "")], TYPES, done.append, Event())
    assert [item.fields["title"] for item in found.items] == ["One"]
    assert done == [1, 2]


def test_address_of_a_doi() -> None:
    entry: dict[str, JsonValue] = {"title": "x", "url": "https://doi.org/10.1000/abc"}
    item = to_item(entry, TYPES, letters("https://doi.org/10.1000/abc"))
    assert item is not None and item.fields == {"title": "x", "DOI": "10.1000/abc"}


def test_problems() -> None:
    def answer(text: str) -> Entries:
        if "bad" in text:
            raise ServiceUnavailable("Too busy")
        return [{"title": text}]

    def attempt(*texts: str) -> tuple[int, list[str]]:
        found = read(Model(answer), [(text, "") for text in texts], TYPES, lambda _: None, Event())
        return len(found.items), found.problems

    assert attempt("a", "bad", "c") == (2, ["Part 2 of 3 could not be read: Too busy."])
    with pytest.raises(ServiceUnavailable):
        attempt("bad")
    asked = []

    def refuse(text: str) -> Entries:
        asked.append(text)
        raise ServiceUnavailable("Too busy")

    with pytest.raises(ServiceUnavailable):
        read(Model(refuse), [("x", "")] * 100, TYPES, lambda _: None, Event())
    assert len(asked) < 20


def test_stop() -> None:
    stopped = Event()
    stopped.set()
    found = read(Model(lambda text: [{"title": "x"}]), [("a", "")], TYPES, lambda _: None, stopped)
    assert not found.items


def test_find_what_is_printed() -> None:
    printed = Printed(
        ["Contents", "1 See Ehrlich, Grund-\nlegung  der Straße, 1913.\n2 Ibid.", "x" * 500 + " Law " + "y" * 500]
    )
    assert printed.find("Grundlegung der STRASSE") == (2, "1 See Ehrlich, Grund- legung der Straße, 1913. 2 Ibid.")
    page, text = printed.find("Law")
    assert page == 3
    assert text.startswith("… x")
    assert text.endswith("y …")
    assert len(text) < 320
    assert printed.find("Invented") == (0, "")
    assert printed.find("…") == (0, "")


def test_a_cancelled_extraction_sends_nothing_more(tmp_path: Path) -> None:
    calls: list[str] = []

    def answer(text: str) -> Entries:
        calls.append(text)
        time.sleep(0.01)
        return []

    def progress(done: int, total: int) -> None:
        raise KeyboardInterrupt

    path = tmp_path / "a.pdf"
    path.write_bytes(simple_pdf("Sociology of law " * 6000))
    with pytest.raises(KeyboardInterrupt):
        Reading(Model(answer)).run(path, progress)
    assert len(calls) < 20
