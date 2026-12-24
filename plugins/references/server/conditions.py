"""Translates the conditions of a search into SQL."""

import json
from collections.abc import MutableMapping

from bibliograph.plugin_api import AllOf, AnyOf, NoneOf, Search, Types, Words, Years, sort_text

NOTHING = "0"
EVERYTHING = "1"


def condition(search: Search, values: MutableMapping[str, str | int | None]) -> str:
    """An SQL condition for rows of `references_items items`.

    Args:
        search: The condition
        values: Parameters of the statement. Those of the condition are added
    """

    def value(content: str) -> str:
        name = f"search{len(values)}"
        values[name] = content
        return f":{name}"

    match search:
        case Words():
            if not any(character.isalnum() for character in search.text):
                return NOTHING
            texts = f"SELECT rowid FROM references_search WHERE references_search MATCH {value(_phrase(search))}"
            places = ""
            if search.places is not None:
                places = f" AND place IN (SELECT value FROM json_each({value(json.dumps(sorted(search.places)))}))"
            return f"items.key IN (SELECT item FROM references_texts WHERE id IN ({texts}){places})"
        case Years():
            limits = ["items.year != ''"]
            if search.first is not None:
                limits.append(f"items.year >= {value(search.first)}")
            if search.last is not None:
                limits.append(f"items.year <= {value(search.last)}")
            return f"({' AND '.join(limits)})"
        case Types():
            return f"items.type IN (SELECT value FROM json_each({value(json.dumps(sorted(search.types)))}))"
        case AllOf():
            return _joined([condition(part, values) for part in search.parts], " AND ") or EVERYTHING
        case AnyOf():
            return _joined([condition(part, values) for part in search.parts], " OR ") or NOTHING
        case NoneOf():
            return f"NOT {_joined([condition(part, values) for part in search.parts], ' OR ') or NOTHING}"


def _joined(parts: list[str], operator: str) -> str:
    return f"({operator.join(parts)})" if parts else ""


def _phrase(words: Words) -> str:
    """A phrase in the syntax of SQLite, in which quotation marks are the only special characters."""
    text = sort_text(words.text).replace("\0", " ").replace('"', " ")
    return f'"{text}"' + ("" if words.exact else " *")
