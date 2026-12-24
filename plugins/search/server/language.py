"""The language in which users search.

Words that follow each other all have to occur, and match the beginning of words. The rest:

- `"exact words"`
- `title:faust`, `author:"Smith, Jane"`: only in one field, by its name in any language of the schema
- `year:1990`, `year:1990-1999`, `year:1990-`, `year:-1999`, `type:book`, `tag:poetry`
- `OR`, `NOT` or `-`, and parentheses. `AND` is allowed. German: `ODER`, `NICHT`, `UND`
"""

import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass

from bibliograph.plugin_api import (
    AllOf,
    AnyOf,
    InvalidRequest,
    NoneOf,
    QueryLanguage,
    Schema,
    Search,
    Types,
    Words,
    Years,
)

MAX_DEPTH = 20
OPERATORS = {"AND": "and", "UND": "and", "OR": "or", "ODER": "or", "NOT": "not", "NICHT": "not"}
YEAR_NAMES = {"year", "jahr"}
TYPE_NAMES = {"type", "typ"}
TAG_NAMES = {"tag", "tags", "schlagwort", "schlagwörter"}
PERSON_NAMES = {"person", "persons", "personen", "creator", "creators", "name"}
OTHER_FIELD_NAMES = {
    "journal": "publicationTitle",
    "publication": "publicationTitle",
    "zeitschrift": "publicationTitle",
    "abstract": "abstractNote",
    "key": "citationKey",
}
"""Short names in addition to those of the schema"""

_YEAR = re.compile(r"\d{4}")


@dataclass(frozen=True)
class _Token:
    """A part of the text."""

    kind: str
    """`words`, `and`, `or`, `not`, `(` or `)`"""
    text: str = ""
    quoted: bool = False
    field: str = ""


class Language(QueryLanguage):
    """See the description of the module."""

    def parse(self, text: str, schema: Schema) -> Search | None:
        """Translate a search."""
        return _Parser(list(_tokens(text)), schema).parse()


def _tokens(text: str) -> Iterator[_Token]:
    position = 0
    while position < len(text):
        character = text[position]
        if character.isspace():
            position += 1
        elif character in "()":
            yield _Token(character)
            position += 1
        elif character == "-" and text[position + 1 : position + 2].strip() and not _follows_word(text, position):
            yield _Token("not")
            position += 1
        else:
            token, position = _read_words(text, position)
            yield token


def _follows_word(text: str, position: int) -> bool:
    return position > 0 and not text[position - 1].isspace() and text[position - 1] != "("


def _read_words(text: str, start: int) -> tuple[_Token, int]:
    """A word or a phrase, with the name of a field if there is one, and the position after it."""
    content, quoted, position = _read_text(text, start)
    if quoted:
        return _Token("words", content, True), position
    if content in OPERATORS:
        return _Token(OPERATORS[content]), position
    name, colon, value = content.partition(":")
    # A colon can also be part of a title or an address
    if not colon or not name.replace("_", "").isalpha() or value.startswith("//"):
        return _Token("words", content), position
    if value:
        return _Token("words", value, False, name), position
    if text[position : position + 1] == '"':
        value, _, position = _read_text(text, position)
        return _Token("words", value, True, name), position
    return _Token("words", name), position


def _read_text(text: str, start: int) -> tuple[str, bool, int]:
    if text[start] == '"':
        end = text.find('"', start + 1)
        end = len(text) if end < 0 else end
        return text[start + 1 : end], True, end + 1
    end = start
    while end < len(text) and not text[end].isspace() and text[end] not in '()"':
        end += 1
    return text[start:end], False, end


class _Parser:
    """Combines the tokens. `OR` binds less than words that follow each other."""

    def __init__(self, tokens: list[_Token], schema: Schema):
        self._tokens = tokens
        self._schema = schema
        self._position = 0

    def parse(self) -> Search | None:
        """All tokens."""
        result = self._any(0)
        if self._position < len(self._tokens):
            raise InvalidRequest("There is a ')' without a '('")
        return result

    def _kind(self) -> str:
        return self._tokens[self._position].kind if self._position < len(self._tokens) else ""

    def _any(self, depth: int) -> Search | None:
        if depth > MAX_DEPTH:
            raise InvalidRequest("There are too many parentheses")
        parts = [self._all(depth)]
        while self._kind() == "or":
            self._position += 1
            parts.append(self._all(depth))
        return _combined(AnyOf, parts)

    def _all(self, depth: int) -> Search | None:
        parts = []
        while (kind := self._kind()) not in ("", "or", ")"):
            if kind == "and":
                self._position += 1
                continue
            parts.append(self._one(depth))
        return _combined(AllOf, parts)

    def _one(self, depth: int) -> Search | None:
        negative = False
        while self._kind() == "not":
            negative = not negative
            self._position += 1
        result: Search | None = None
        if self._kind() == "(":
            self._position += 1
            result = self._any(depth + 1)
            if self._kind() != ")":
                raise InvalidRequest("A ')' is missing")
            self._position += 1
        elif self._kind() == "words":
            result = self._condition(self._tokens[self._position])
            self._position += 1
        return NoneOf(parts=[result]) if negative and result else result

    def _condition(self, token: _Token) -> Search | None:
        name = token.field.casefold()
        if name in YEAR_NAMES:
            return _years(token.text)
        if name in TYPE_NAMES:
            return Types(types=self._types(token.text))
        if not any(character.isalnum() for character in token.text):
            return None  # A dash between words, for example
        places = self._places(name) if name else None
        return Words(text=token.text.rstrip("*"), exact=token.quoted and not token.text.endswith("*"), places=places)

    def _types(self, text: str) -> frozenset[str]:
        labels = _names(self._schema.types, [labels.types for labels in self._schema.labels.values()])
        found = labels.get(_plain(text))
        if not found:
            raise InvalidRequest(f"There is no type '{text}'")
        return frozenset(found)

    def _places(self, name: str) -> frozenset[str]:
        if name in TAG_NAMES:
            return frozenset(["tags"])
        every_role = {role for info in self._schema.types.values() for role in info.creators}
        if name in PERSON_NAMES:
            return frozenset(f"role:{role}" for role in every_role)
        labels = self._schema.labels.values()
        roles = _names(every_role, [entry.creators for entry in labels]).get(_plain(name), set())
        fields = _names(self._schema.fields, [entry.fields for entry in labels]).get(_plain(name), set())
        # A title is also the name of a law, and so on
        general = {OTHER_FIELD_NAMES.get(name, name), *fields}
        fields = fields | {field for base in general for field in self._schema.fields_for(base)}
        if not roles and not fields:
            raise InvalidRequest(f"There is no field '{name}'")
        return frozenset([*(f"role:{role}" for role in roles), *(f"field:{field}" for field in fields)])


def _combined(kind: type[AllOf] | type[AnyOf], parts: Iterable[Search | None]) -> Search | None:
    present = [part for part in parts if part is not None]
    return kind(parts=present) if len(present) > 1 else next(iter(present), None)


def _plain(name: str) -> str:
    """A name without case and spaces, because the name of a field ends at a space."""
    return "".join(character for character in name.casefold() if character.isalnum())


def _names(ids: Iterable[str], labels: Iterable[Mapping[str, str]]) -> dict[str, set[str]]:
    """The IDs by all their names. A name can stand for several."""
    names: dict[str, set[str]] = {}
    known = list(ids)
    for each in known:
        names.setdefault(_plain(each), set()).add(each)
    for language in labels:
        for each in known:
            if each in language:
                names.setdefault(_plain(language[each]), set()).add(each)
    return names


def _years(text: str) -> Years:
    first, dash, last = (part.strip() for part in text.replace("–", "-").partition("-"))
    if not dash:
        last = first
    if any(year and not _YEAR.fullmatch(year) for year in (first, last)) or not (first or last):
        raise InvalidRequest(f"'{text}' is no year. Examples: 1990, 1990-1999, 1990-, -1999")
    return Years(first=first or None, last=last or None)
