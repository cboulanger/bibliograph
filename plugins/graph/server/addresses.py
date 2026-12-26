"""The addresses of items: how they are written outside of Bibliograph, and what they stand for."""

from collections.abc import Callable, Mapping
from urllib.parse import quote

from bibliograph.plugin_api import InvalidRequest
from pyoxigraph import NamedNode

LOCAL = "bibliograph://items/"
"""Stands for the base address while users edit relations as text. It appears there only if they write it"""

MISSING = "There are no addresses for items yet. An administrator enters the base address once: menu Admin, Plugins, Knowledge graph"


class Addresses:
    """The addresses of items as seen from one library."""

    def __init__(self, library: str, base: str, prefix: Callable[[str], str | None] = lambda _: None):
        """
        Args:
            library: ID of the library
            base: What the addresses in our own libraries begin with, before the ID of the library
            prefix: What the addresses in a library of another system begin with, see `ItemAddresses`
        """
        self._library = library
        self._base = base
        self._prefix = prefix
        self._known: dict[str, str | None] = {}

    def of(self, item: str) -> str:
        """The address of an item.

        Args:
            item: `key` or `library/key`, as in statements

        Raises:
            InvalidRequest: If the installation has no base address yet
        """
        library, _, key = item.rpartition("/")
        library = library or self._library
        if library not in self._known:
            self._known[library] = self._prefix(library)
        prefix = self._known[library]
        if prefix is None and not self._base:
            raise InvalidRequest(MISSING)
        return f"{f'{self._base}{library}/' if prefix is None else prefix}{key}"


def item_at(iri: str, library: str, prefixes: Mapping[str, str | None]) -> str | None:
    """The item with an address, as `key` or `library/key`, or None if it is not the address of an item.

    Args:
        iri: The address
        library: ID of the library in which it is mentioned
        prefixes: What addresses begin with, with the ID of their library, or None if the ID follows
    """
    for prefix, owner in prefixes.items():
        if not prefix or not iri.startswith(prefix):
            continue
        rest = iri[len(prefix) :]
        found, slash, key = rest.partition("/") if owner is None else (owner, "/", rest)
        if slash and key and "/" not in key:
            return key if found == library else f"{found}/{key}"
    return None


def node(iri: str) -> NamedNode:
    """An address for a triple. Characters that are not allowed there are encoded."""
    try:
        return NamedNode(iri)
    except ValueError:
        scheme, _, rest = iri.partition(":")
        return NamedNode(f"{scheme}:{quote(rest, safe='/?#@!$&()*+,;=:~')}")
