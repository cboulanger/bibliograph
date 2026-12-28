"""Recognizes whether two references are the same publication. See the README."""

import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum

__all__ = ["Index", "Match", "Work", "comparable", "main_title", "match"]

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "ø": "oe", "æ": "ae", "å": "aa", "œ": "oe"})
_SUBTITLE = (":", ". ", " -", " – ", " — ", " , ", "? ", "! ")
"""What can stand between title and subtitle. Old records of the French national library have a comma between spaces, and
GROBID leaves out the space after a dash"""
_LONG_TITLE = 25
"""With so many letters, a title is not one that a journal uses again and again, as "Editorial" is"""
_ABBREVIATION = 4
"""A word with so many letters and a full stop, such as "Dr." or "Hrsg.", can be an abbreviation"""


@dataclass(frozen=True)
class Work:
    """What is known about a publication. Everything can be missing."""

    ids: tuple[str, ...] = ()
    """Identifiers as `kind:value`, in a form in which they can be compared"""
    title: str = ""
    author: str = ""
    """Family name of the first author or editor"""
    year: str = ""
    is_part: bool = False
    """Whether it has appeared in something else, such as an article or a chapter"""
    container: str = ""
    """Title of the journal or book in which it has appeared"""
    volume: str = ""
    first_page: str = ""


class Match(Enum):
    """How well a record fits a publication."""

    CERTAIN = "certain"
    """The same publication"""
    PROBABLE = "probable"
    """Probably the same, but somebody has to look"""
    OTHER_EDITION = "other_edition"
    """The same title and author, but another year"""
    NONE = "none"
    """Something else, or not enough is known"""


def main_title(title: str) -> str:
    """A title without its subtitle, to search for it. A full stop after an abbreviation does not end it."""
    ends = [end for mark in _SUBTITLE if mark != ". " and (end := title.find(mark)) > 0]
    end = title.find(". ")
    while end > 0:
        word = title[:end].rpartition(" ")[2]
        if len(word) > _ABBREVIATION and word.isalpha():
            ends.append(end)
            break
        end = title.find(". ", end + 1)
    return title[: min(ends)].strip() if ends else title.strip()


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

    def same(self, work: Work, but_not: Iterable[str] = ()) -> str | None:
        """The first publication that has one of the identifiers, in the order of the identifiers.

        Args:
            work: What to look for
            but_not: Keys that are of no interest
        """
        excluded = set(but_not)
        found = (key for each in work.ids for key in self._by_id.get(each, ()))
        return next((key for key in found if key not in excluded), None)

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


def match(wanted: Work, found: Sequence[Work], *, is_complete: bool = True) -> list[Match]:
    """How well each of the records that a database has found fits a publication. At most one of them is certain.

    Args:
        wanted: The publication
        found: All records from one database
        is_complete: Whether the database has found nothing else. Otherwise, only an identifier makes a record certain
    """
    entry = _entry(wanted)
    results = [_match(entry, _entry(each), is_complete) for each in found]
    # Two records can be two printings, or the same one twice. Nobody but the user can decide
    if results.count(Match.CERTAIN) > 1:
        return [Match.PROBABLE if each is Match.CERTAIN else each for each in results]
    return results


def _match(wanted: _Entry, found: _Entry, is_complete: bool) -> Match:
    one, other = wanted.work, found.work
    has_same_title = _has_same_title(wanted, found) if wanted.title and found.title else not wanted.title
    years = {comparable(one.year), comparable(other.year)} - {""}
    shared = set(one.ids) & set(other.ids)
    if shared:
        # An ISBN can stand for several printings
        is_exact = len(years) < 2 or any(not each.startswith("isbn:") for each in shared)
        if not has_same_title:
            return Match.PROBABLE
        return Match.CERTAIN if is_exact else Match.OTHER_EDITION
    author = comparable(one.author)
    if not wanted.title or not has_same_title or not author or author != comparable(other.author):
        return Match.NONE
    if len(years) > 1 and not _is_published_online_first(wanted, found):
        return Match.OTHER_EDITION
    if not comparable(one.year) or not comparable(other.year) or not is_complete or _differs(one, other):
        return Match.PROBABLE
    if one.is_part or other.is_part:
        return Match.CERTAIN if one.is_part and other.is_part and _is_same_place(one, other) else Match.PROBABLE
    return Match.CERTAIN


def _is_same_place(one: Work, other: Work) -> bool:
    """Whether two parts have appeared at the same place. Names of journals are often abbreviated."""
    volume, page = comparable(one.volume), comparable(one.first_page)
    if _has_same_container(one, other):
        return True
    return bool(volume and page) and (volume, page) == (comparable(other.volume), comparable(other.first_page))


def _has_same_container(one: Work, other: Work) -> bool:
    container = _comparable_container(one.container)
    return bool(container) and container == _comparable_container(other.container)


def _comparable_container(name: str) -> str:
    """Without an article, and without a volume before the name, as in "(2017) 105 Energy Policy"."""
    words = name.replace("&", " and ").split()
    while words and (not comparable(words[0]) or comparable(words[0]).isdecimal()):
        words.pop(0)
    if len(words) > 1 and words[0].casefold() == "the":
        words.pop(0)
    return comparable(" ".join(words))


def _is_published_online_first(wanted: _Entry, found: _Entry) -> bool:
    """Whether the years differ only because an article was online before its issue appeared, or the other way round."""
    one, other = wanted.work, found.work
    years = one.year.strip(), other.year.strip()
    if not all(len(year) == 4 and year.isascii() and year.isdecimal() for year in years):
        return False
    is_long = min(len(wanted.title), len(found.title)) >= _LONG_TITLE
    is_near = abs(int(years[0]) - int(years[1])) == 1
    if len({comparable(one.volume), comparable(other.volume)} - {""}) > 1:
        return False
    return is_near and is_long and one.is_part and other.is_part and _has_same_container(one, other)


def _differs(one: Work, other: Work) -> bool:
    """Whether both have identifiers of the same kind, but none in common."""
    kinds = {each.partition(":")[0] for each in one.ids}
    shared = [each for each in other.ids if each.partition(":")[0] in kinds]
    return bool(shared) and not any(each in one.ids for each in shared)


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
    return _has_same_title(one, other) and not _differs(one.work, other.work)


def _has_same_title(one: _Entry, other: _Entry) -> bool:
    """Whether the titles are the same, also if one of them has no subtitle."""
    return one.title in (other.title, other.main_title) or one.main_title == other.title
