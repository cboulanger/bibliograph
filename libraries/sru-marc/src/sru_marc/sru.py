"""Search with SRU, see https://www.loc.gov/standards/sru/."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from xml.etree import ElementTree

from .marc import Record

VERSIONS = ("1.1", "1.2")
"""The first one is asked for, unless the server does not support it"""
UNSUPPORTED_VERSION = "diagnostic/1/5"

Ask = Callable[[dict[str, str | int]], bytes]
"""Sends a request with these parameters to the server and returns the content of the answer"""


class SruError(Exception):
    """The server refuses a search, or answers something else. The message can be shown to users."""


class NoSruServer(SruError):
    """There is something else at the address, such as an ordinary web page."""


@dataclass(frozen=True)
class Page:
    """A part of the results."""

    total: int
    """The number of all results"""
    records: list[Record]


class Sru:
    """A server."""

    def __init__(self, ask: Ask, schema: str):
        """
        Args:
            ask: Sends the requests. What it raises is not changed
            schema: Name of the format in which the server supplies MARC 21
        """
        self._ask = ask
        self._schema = schema

    def search(self, query: str, *, start: int = 1, limit: int = 10) -> Page:
        """Search for records.

        Args:
            query: In the language CQL, with the indexes of the server, see `all_words`
            start: Number of the first result, from 1
            limit: Maximum number of results. Servers can return less

        Raises:
            SruError: If there is no usable answer
        """
        root = _request(
            self._ask,
            {
                "operation": "searchRetrieve",
                "query": query,
                "startRecord": start,
                "maximumRecords": limit,
                "recordSchema": self._schema,
            },
        )
        total = next((element.text for element in _find(root, "numberOfRecords")), None)
        if total is None or not total.strip().isdecimal():
            raise SruError(f"The search is refused. {_reason(root)}".strip())
        records = [Record(element) for data in _find(root, "recordData") for element in _find(data, "record")]
        return Page(int(total), records)


def all_words(condition: str, text: str, limit: int | None = None) -> str:
    """A query for records in which all words of a text occur, or nothing if the text has no words.

    Args:
        condition: For one word, with the placeholder `{word}` in quotes, such as `PER="{word}"`
        text: From a user. Characters that have a meaning in the query are left out
        limit: Only the first words, because servers refuse long addresses
    """
    words = "".join(" " if character in '"\\*?^()' else character for character in text).split()
    words = [word for word in words if any(character.isalnum() for character in word)]
    return " and ".join(condition.replace("{word}", word) for word in words[:limit])


def _request(ask: Ask, parameters: dict[str, str | int]) -> ElementTree.Element:
    """Ask in the first version that the server supports."""
    for version in VERSIONS:
        root = _parse(ask({"version": version, **parameters}))
        problems = (uri for problem in _find(root, "diagnostic") for uri in _texts(problem, "uri"))
        if not any(uri.endswith(UNSUPPORTED_VERSION) for uri in problems):
            break
    return root


def _parse(content: bytes) -> ElementTree.Element:
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as error:
        raise NoSruServer("The answer cannot be read") from error
    if _name(root) == "html":
        raise NoSruServer("The answer is a web page")
    return root


def _reason(root: ElementTree.Element) -> str:
    """Why the server refuses something. Some servers put the kind of problem into the details, others into the message."""
    for problem in _find(root, "diagnostic"):
        texts = (text for name in ("details", "message") for text in _texts(problem, name))
        return ": ".join(dict.fromkeys(texts))
    return ""


def _texts(element: ElementTree.Element, name: str) -> Iterator[str]:
    """The texts of all elements with a name, without those that are empty."""
    return (text for each in _find(element, name) if (text := " ".join((each.text or "").split())))


def _name(element: ElementTree.Element) -> str:
    return element.tag.rpartition("}")[2]


def _find(element: ElementTree.Element, name: str) -> Iterator[ElementTree.Element]:
    """All elements with a name below another one, whatever their namespace is."""
    return (child for child in element.iter() if child is not element and _name(child) == name)
