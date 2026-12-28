"""What a server tells about itself, see https://www.loc.gov/standards/sru/explain/."""

from dataclasses import dataclass
from xml.etree import ElementTree

from .sru import Ask, SruError, _find, _name, _request


@dataclass(frozen=True)
class Index:
    """Something in which the server can search."""

    name: str
    """For queries, such as `dc.title`"""
    title: str
    """For users, in the language of the server. Empty if there is none"""
    names: tuple[str, ...] = ()
    """All names, because servers often add one that is the same everywhere, such as `cql.anywhere`"""


@dataclass(frozen=True)
class Schema:
    """A format of the records."""

    name: str
    """For `Sru`"""
    title: str
    is_marc21: bool
    is_unimarc: bool = False


@dataclass(frozen=True)
class Explanation:
    """The description of a server."""

    title: str
    """Name of the database. Empty if there is none"""
    indexes: list[Index]
    schemas: list[Schema]


def explain(ask: Ask) -> Explanation:
    """Let a server describe itself.

    Args:
        ask: Sends the request, see `Sru`

    Raises:
        NoSruServer: If there is something else at the address
        SruError: If the server does not describe itself
    """
    root = _request(ask, {"operation": "explain"})
    description = next(_find(root, "explain"), None)
    if description is None:
        raise SruError("The server does not describe itself")
    database = next(_find(description, "databaseInfo"), None)
    # Several entries can have the same name
    indexes = {index.name: index for each in _find(description, "index") if (index := _index(each))}
    schemas = {
        name: _schema(each, name) for each in _find(description, "schema") if (name := each.get("name", "").strip())
    }
    return Explanation("" if database is None else _title(database), list(indexes.values()), list(schemas.values()))


def _index(element: ElementTree.Element) -> Index | None:
    if element.get("search") == "false":
        return None
    names = []
    for each in _find(element, "name"):
        name, prefix = (each.text or "").strip(), each.get("set", "").strip()
        if name:
            names.append(f"{prefix}.{name}" if prefix else name)
    return Index(names[0], _title(element), tuple(names)) if names else None


def _schema(element: ElementTree.Element, name: str) -> Schema:
    # Servers write the namespace, the address of the XML schema, or the name in the register of SRU
    marks = f"{element.get('identifier', '')} {element.get('location', '')}".lower()
    is_marc21 = any(mark in marks for mark in ("marc21/slim", "marc21slim", "info:srw/schema/1/marcxml"))
    return Schema(name, _title(element), is_marc21, "unimarc" in f"{marks} {name.lower()}")


def _title(element: ElementTree.Element) -> str:
    """The title that the server prefers, or else the first."""
    titles = [each for each in element if _name(each) == "title"]
    titles.sort(key=lambda each: each.get("primary") != "true")
    return next((text for each in titles if (text := " ".join((each.text or "").split()))), "")
