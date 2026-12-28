"""Recognizes whether two references are the same publication. See the README."""

import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

__all__ = ["Index", "Work", "comparable"]

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "ø": "oe", "æ": "ae", "å": "aa", "œ": "oe"})
_SUBTITLE = (":", ". ", " - ", " – ", " — ", "? ", "! ")
"""What can stand between title and subtitle"""


@dataclass(frozen=True)
class Work:
    """What is known about a publication. Everything can be missing."""

    ids: tuple[str, ...] = ()
    """Identifiers as `kind:value`, in a form in which they can be compared"""
    title: str = ""
    author: str = ""
    """Family name of the first author or editor"""
    year: str = ""


def comparable(text: str) -> str:
    """Only the letters and digits of a text, without case and accents."""
    text = unicodedata.normalize("NFC", text).casefold().translate(_UMLAUTS)
    return "".join(each for each in unicodedata.normalize("NFKD", text) if each.isalnum())


@dataclass(frozen=True)
class _Entry:
    work: Work
    place: tuple[str, str] | None
    """Author and year. None if something is missing for a comparison without identifiers"""
    title: str
    main_title: str


class Index:
    """Publications by keys of the caller."""

    def __init__(self) -> None:
        self._entries: dict[str, _Entry] = {}
        self._by_id: dict[str, dict[str, None]] = {}
        """The keys in the order in which they were added"""
        self._by_place: dict[tuple[str, str], dict[str, None]] = {}

    def __len__(self) -> int:
        return len(self._entries)

    def put(self, key: str, work: Work) -> None:
        """Add a publication, or replace what is known about it."""
        self.remove(key)
        entry = _entry(work)
        self._entries[key] = entry
        for identifier in work.ids:
            self._by_id.setdefault(identifier, {})[key] = None
        if entry.place:
            self._by_place.setdefault(entry.place, {})[key] = None

    def remove(self, key: str) -> None:
        """Forget a publication. Nothing happens if there is none with this key."""
        entry = self._entries.pop(key, None)
        if entry is None:
            return
        for identifier in entry.work.ids:
            _take_out(self._by_id, identifier, key)
        if entry.place:
            _take_out(self._by_place, entry.place, key)

    def same(self, work: Work) -> str | None:
        """The first publication that has one of the identifiers, in the order of the identifiers."""
        return next((key for each in work.ids for key in self._by_id.get(each, ())), None)

    def similar(self, work: Work, but_not: Iterable[str] = ()) -> str | None:
        """The first publication that is probably the same, according to title, author and year.

        Args:
            work: What to look for
            but_not: Keys that are known to be something else
        """
        entry = _entry(work)
        if not entry.place:
            return None
        excluded = set(but_not)
        found = (key for key in self._by_place.get(entry.place, ()) if key not in excluded)
        return next((key for key in found if _is_similar(entry, self._entries[key])), None)


def _take_out[K](index: dict[K, dict[str, None]], place: K, key: str) -> None:
    index[place].pop(key)
    if not index[place]:
        del index[place]


def _entry(work: Work) -> _Entry:
    title, author, year = comparable(work.title), comparable(work.author), comparable(work.year)
    ends = [end for mark in _SUBTITLE if (end := work.title.find(mark)) > 0]
    main_title = comparable(work.title[: min(ends)]) if ends else title
    return _Entry(work, (author, year) if title and author and year else None, title, main_title or title)


def _is_similar(one: _Entry, other: _Entry) -> bool:
    if one.title != other.title and one.main_title != other.title and one.title != other.main_title:
        return False
    kinds = {each.partition(":")[0]: each for each in one.work.ids}
    shared = [each for each in other.work.ids if each.partition(":")[0] in kinds]
    return not shared or any(each in one.work.ids for each in shared)
