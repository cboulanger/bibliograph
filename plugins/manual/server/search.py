"""Search in the sections of the manual.

The rules are those of PDF-TEI-Editor (`app/src/modules/manual-search.js`): all words have to occur in a section, its
heading or the title of its page, each as the beginning of a word. What counts is where they occur.
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

_WORD = re.compile(r"[^\W_]+")

TITLE = 8.0
"""Weight of a word in the title of the page, for the section at its beginning"""
HEADING = 5.0
TEXT = 1.0
TITLE_ELSEWHERE = 0.5
"""Weight of a word that is only in the title of the page, for all other sections"""

MAX_PAGES = 10
SECTIONS_OF_PAGE = 3
EXCERPT = 100
"""Approximate length of an excerpt"""


def fold(text: str) -> str:
    """Lower case, without accents."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(letter for letter in decomposed if not unicodedata.combining(letter)).lower()


def words_of(text: str) -> list[str]:
    """The words of a text, folded."""
    return _WORD.findall(fold(text))


@dataclass(frozen=True)
class Section:
    """A heading with the text up to the next one."""

    title: str
    """Title of the page"""
    heading: str
    """Empty for the beginning of the page, whose heading is the title"""
    anchor: str
    text: str
    title_words: list[str]
    heading_words: list[str]
    text_words: list[str]

    @classmethod
    def create(cls, title: str, heading: str, anchor: str, text: str) -> "Section":
        """Prepare a section for the search."""
        return cls(title, heading, anchor, text, words_of(title), words_of(heading or title), words_of(text))


@dataclass(frozen=True)
class Query:
    """What to search for."""

    words: list[str]
    phrases: list[list[str]]
    """Words in quotation marks, which have to occur in this order"""

    @classmethod
    def parse(cls, text: str) -> "Query":
        """Read what the user has entered."""
        parts = text.split('"')
        # A quotation mark without its counterpart means nothing
        phrases = [words_of(part) for part in parts[1 : len(parts) - 1 : 2]]
        return cls(words_of(text), [phrase for phrase in phrases if phrase])


@dataclass(frozen=True)
class Hit:
    """A section that was found."""

    path: str
    section: Section
    score: float
    excerpt: str
    """Text around the first word, or empty if the heading contains all words"""


def score(section: Section, query: Query) -> float:
    """How well a section fits, 0 if it does not."""
    heading_weight = HEADING if section.heading else TITLE
    fields = [
        (section.heading_words, heading_weight),
        (section.text_words, TEXT),
        (section.title_words, TITLE_ELSEWHERE),
    ]
    total = 0.0
    for word in query.words:
        # The best place counts, and there a whole word more than the beginning of one
        best = max((weight + (found == 2) for words, weight in fields if (found := _occurs(words, word))), default=0.0)
        if not best:
            return 0
        total += best
    for phrase in query.phrases:
        if not _contains(section.heading_words, phrase) and not _contains(section.text_words, phrase):
            return 0
    if len(query.words) > 1:
        if _contains(section.heading_words, query.words):
            total += 5
        elif _contains(section.text_words, query.words):
            total += 2
    return total


def search(pages: Iterable[tuple[str, Sequence[Section]]], query: Query) -> list[Hit]:
    """Find sections. Those of the same page follow each other, the page with the best one comes first.

    Args:
        pages: Paths of the pages with their sections, in the order of the table of contents
        query: What to search for
    """
    if not query.words:
        return []
    found: list[list[tuple[float, Section]]] = []
    paths: dict[int, str] = {}
    for path, sections in pages:
        hits = [(points, section) for section in sections if (points := score(section, query))]
        if hits:
            hits.sort(key=lambda hit: -hit[0])
            paths[len(found)] = path
            found.append(hits)
    order = sorted(range(len(found)), key=lambda index: -found[index][0][0])
    return [
        Hit(paths[index], section, points, _excerpt_of(section, query))
        for index in order[:MAX_PAGES]
        for points, section in found[index][:SECTIONS_OF_PAGE]
    ]


def excerpt(text: str, words: Sequence[str], length: int = EXCERPT) -> str:
    """Part of a text around the first of the words, or its beginning if none occurs."""
    place = next((m.start() for m in _WORD.finditer(text) if fold(m.group()).startswith(tuple(words))), 0)
    start = max(0, place - length // 3)
    end = min(len(text), start + length)
    if start:
        # Not in the middle of a word
        space = text.find(" ", start, place)
        start = space + 1 if space >= 0 else start
    if end < len(text):
        space = text.rfind(" ", place, end)
        end = space if space > place else end
    return f"{'… ' if start else ''}{text[start:end]}{' …' if end < len(text) else ''}"


def _excerpt_of(section: Section, query: Query) -> str:
    in_heading = all(_occurs(section.heading_words, word) for word in query.words)
    return "" if in_heading or not section.text else excerpt(section.text, query.words)


def _occurs(words: Sequence[str], word: str) -> int:
    """0: not at all, 1: as the beginning of a word, 2: as a word."""
    if word in words:
        return 2
    return int(any(candidate.startswith(word) for candidate in words))


def _contains(words: Sequence[str], phrase: Sequence[str]) -> bool:
    """Whether words follow each other. The last one may be only the beginning of a word."""
    return f" {' '.join(phrase)}" in f" {' '.join(words)}"
