"""Names in BibTeX files: `First von Last`, `von Last, First` and `von Last, Jr, First`, joined by `and`.

A name in braces has only one part, as those of organisations. A suffix such as "Jr." is stored after the given name, as in
Zotero.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from .latex import from_text, to_text


@dataclass(frozen=True)
class Name:
    """A name as printed."""

    family: str
    """The family name with prefixes, or the whole name"""
    given: str | None = None


def read_names(latex: str) -> list[Name]:
    """The names in a field."""
    names = []
    words: list[str] = []
    for word in [*_words(latex), "and"]:
        if word.lower() != "and":
            words.append(word)
            continue
        name = _read_name(words)
        if name:
            names.append(name)
        words = []
    return names


def write_names(names: Sequence[Name]) -> str:
    """The value of a field with these names."""
    return " and ".join(_write_name(name) for name in names)


def _words(latex: str) -> Iterator[str]:
    """Words and commas outside of braces."""
    depth = 0
    word: list[str] = []
    for position, character in enumerate(latex):
        depth = max(0, depth + (character == "{") - (character == "}"))
        # `\ ` and `\~` belong to a word
        separates = depth == 0 and character in " \t\r\n,~" and latex[position - 1 : position] != "\\"
        if not separates or character == "}":
            word.append(character)
            continue
        if word:
            yield "".join(word)
            word = []
        if character == ",":
            yield ","
    if word:
        yield "".join(word)


def _read_name(words: list[str]) -> Name | None:
    parts: list[list[str]] = [[]]
    for word in words:
        if word == ",":
            parts.append([])
        else:
            parts[-1].append(word)
    while len(parts) > 1 and not parts[-1]:
        parts.pop()
    if len(parts) == 1:
        family, given = _split(parts[0])
    elif len(parts) == 2:
        family, given = parts
    else:
        family = parts[0]
        suffix = _text(parts[1])
        rest = " ".join(_text(part) for part in parts[2:]).strip()
        return _name(_text(family), ", ".join(part for part in (rest, suffix) if part))
    return _name(_text(family), _text(given))


def _name(family: str, given: str) -> Name | None:
    if not family:
        return Name(given) if given else None
    return Name(family, given or None)


def _split(words: list[str]) -> tuple[list[str], list[str]]:
    """Family and given names of a name without comma. The family name starts with the first word in lower case."""
    first = next((index for index, word in enumerate(words[:-1]) if _is_lower(word)), len(words) - 1)
    return words[first:], words[:first]


def _is_lower(word: str) -> bool:
    if word.startswith("{") and not word.startswith("{\\"):
        return False
    letter = next((character for character in to_text(word) if character.isalpha()), "")
    return letter.islower()


def _text(words: list[str]) -> str:
    return to_text(" ".join(words))


def _write_name(name: Name) -> str:
    if not name.given or not name.family:
        whole = name.family or name.given or ""
        return from_text(whole) if len(whole.split()) == 1 and _is_plain(whole) else f"{{{from_text(whole)}}}"
    given, comma, suffix = name.given.rpartition(", ")
    is_clean = (given, suffix) == (given.strip(), suffix.strip())
    if comma and given and suffix and is_clean and "," not in given + suffix and _is_plain(suffix):
        return f"{_part(name.family)}, {_part(suffix)}, {_part(given)}"
    return f"{_part(name.family)}, {_part(name.given)}"


def _part(text: str) -> str:
    return from_text(text) if _is_plain(text) else f"{{{from_text(text)}}}"


def _is_plain(text: str) -> bool:
    """Whether the text can stand without braces. A formula could contain a separator."""
    return not any(mark in text for mark in ",$") and "and" not in text.lower().split()
