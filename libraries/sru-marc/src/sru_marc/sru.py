"""Search with SRU, see https://www.loc.gov/standards/sru/."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from xml.etree import ElementTree

from .marc import Record

VERSION = "1.1"

Ask = Callable[[dict[str, str | int]], bytes]
"""Sends a request with these parameters to the server and returns the content of the answer"""


class SruError(Exception):
    """The server refuses a search, or answers something else. The message can be shown to users."""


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
        content = self._ask(
            {
                "version": VERSION,
                "operation": "searchRetrieve",
                "query": query,
                "startRecord": start,
                "maximumRecords": limit,
                "recordSchema": self._schema,
            }
        )
        try:
            root = ElementTree.fromstring(content)
        except ElementTree.ParseError as error:
            raise SruError("The answer cannot be read") from error
        total = next((element.text for element in _find(root, "numberOfRecords")), None)
        if total is None or not total.strip().isdecimal():
            messages = (each.text for problem in _find(root, "diagnostic") for each in _find(problem, "message"))
            raise SruError(f"The search is refused. {next(messages, '') or ''}".strip())
        records = [Record(element) for data in _find(root, "recordData") for element in _find(data, "record")]
        return Page(int(total), records)


def all_words(condition: str, text: str) -> str:
    """A query for records in which all words of a text occur, or nothing if the text has no words.

    Args:
        condition: For one word, with the placeholder `{word}` in quotes, such as `PER="{word}"`
        text: From a user. Characters that have a meaning in the query are left out
    """
    words = "".join(" " if character in '"\\*?^' else character for character in text).split()
    words = [word for word in words if any(character.isalnum() for character in word)]
    return " and ".join(condition.replace("{word}", word) for word in words)


def _find(element: ElementTree.Element, name: str) -> Iterator[ElementTree.Element]:
    """All elements with a name below another one, whatever their namespace is."""
    return (child for child in element.iter() if child is not element and child.tag.rpartition("}")[2] == name)
