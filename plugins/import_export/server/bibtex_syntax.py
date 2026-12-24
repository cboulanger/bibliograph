"""The syntax of BibTeX files, without the meaning of types and fields."""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")

# An entry ends at the latest where the next line starts with one. So a missing brace damages only one entry
_START = re.compile(r"^[ \t]*@[ \t]*[A-Za-z]+[ \t]*[{(]", re.MULTILINE)
_TYPE = re.compile(r"@\s*([A-Za-z]+)\s*([{(])")
_FIELD_NAME = re.compile(r"[^\s=,{}()\"#%']+")
_BARE = re.compile(r"[^\s,{}()\"#%']+")
_DELIMITER = re.compile(r'[{}"]')


@dataclass
class Entry:
    """An entry. The names of the type and the fields are in lower case."""

    type: str
    key: str
    fields: dict[str, str] = field(default_factory=dict)
    """Values in LaTeX, without the outer braces"""


class _SyntaxProblem(Exception):
    """The text at a position makes no sense."""

    def __init__(self, message: str, position: int):
        super().__init__(message)
        self.position = position


def read_entries(text: str) -> tuple[list[Entry], list[str]]:
    """All entries of a file with the values of abbreviations, and descriptions of mistakes."""
    entries: list[Entry] = []
    problems: list[str] = []
    macros = {month: month for month in MONTHS}
    starts = [found.start() for found in _START.finditer(text)]
    if not starts or starts[0] > 0:
        starts.insert(0, 0)
    line, counted = 1, 0
    for start, end in zip(starts, [*starts[1:], len(text)], strict=True):
        reader = _Reader(text[start:end], macros, problems)
        try:
            entries += reader.entries()
        except _SyntaxProblem as problem:
            position = start + problem.position
            line += text.count("\n", counted, position)
            counted = position
            problems.append(f"Line {line}: {problem}")
    return entries, problems


def write_entry(entry: Entry) -> str:
    """The text of an entry."""
    lines = [f"@{entry.type}{{{entry.key},"]
    lines += [
        f"  {name} = {value if is_month(name, value) else f'{{{value}}}'}," for name, value in entry.fields.items()
    ]
    return "\n".join([*lines, "}"])


def is_month(name: str, value: str) -> bool:
    """Whether a value is one of the abbreviations that BibTeX styles define."""
    return name == "month" and value in MONTHS


class _Reader:
    """Reads a piece of a file that usually contains one entry."""

    def __init__(self, text: str, macros: dict[str, str], problems: list[str]):
        self._text = text
        self._macros = macros
        self._problems = problems
        self._position = 0

    def entries(self) -> Iterator[Entry]:
        while (start := self._text.find("@", self._position)) >= 0:
            found = _TYPE.match(self._text, start)
            if found is None:
                self._position = start + 1
                continue
            self._position = found.end()
            kind, close = found[1].lower(), "}" if found[2] == "{" else ")"
            if kind in ("comment", "preamble"):
                return
            if kind == "string":
                self._macros.update({name: value for name, value in self._fields(close)})
                continue
            key = self._key(close)
            entry = Entry(kind, key)
            for name, value in self._fields(close):
                # BibTeX uses the first one too
                entry.fields.setdefault(name, value)
            yield entry

    def _key(self, close: str) -> str:
        end = self._position
        while end < len(self._text) and self._text[end] not in f",{close}\n":
            end += 1
        key = self._text[self._position : end].strip()
        if "=" in key:
            return ""  # The key is missing
        self._position = end
        return key

    def _fields(self, close: str) -> Iterator[tuple[str, str]]:
        while True:
            self._skip(",")
            if self._text.startswith(close, self._position):
                self._position += 1
                return
            found = _FIELD_NAME.match(self._text, self._position)
            if found is None:
                raise _SyntaxProblem("The entry does not end here, or the name of a field is missing", self._position)
            self._position = found.end()
            self._skip()
            if not self._text.startswith("=", self._position):
                raise _SyntaxProblem(f"There is no value for '{found.group()}'", found.start())
            self._position += 1
            yield found.group().lower(), self._value()

    def _value(self) -> str:
        parts = []
        while True:
            self._skip()
            parts.append(self._part())
            self._skip()
            if not self._text.startswith("#", self._position):
                return "".join(parts).strip()
            self._position += 1

    def _part(self) -> str:
        start = self._position
        opening = self._text[start : start + 1]
        if opening and opening in '{"':
            end = self._end_of(opening, start + 1)
            self._position = end + 1
            return self._text[start + 1 : end]
        found = _BARE.match(self._text, start)
        if found is None:
            raise _SyntaxProblem("A value is missing", start)
        self._position = found.end()
        text = found.group()
        if text.isdigit():
            return text
        value = self._macros.get(text.lower())
        if value is None:
            self._problems.append(f"The abbreviation '{text}' is not defined")
            return text
        return value

    def _end_of(self, opening: str, start: int) -> int:
        depth = 0
        for found in _DELIMITER.finditer(self._text, start):
            match found.group():
                case "{":
                    depth += 1
                case "}" if depth == 0 and opening == "{":
                    return found.start()
                case "}":
                    depth -= 1
                case '"' if depth == 0 and opening == '"':
                    return found.start()
        raise _SyntaxProblem("The end of this value is missing", start)

    def _skip(self, also: str = "") -> None:
        while self._position < len(self._text) and (
            self._text[self._position].isspace() or self._text[self._position] in also
        ):
            self._position += 1


def with_inherited(entries: list[Entry]) -> list[Entry]:
    """Entries with the fields that they take over from another one through `crossref`."""
    by_key: Mapping[str, Entry] = {entry.key.lower(): entry for entry in entries if entry.key}
    result = []
    for entry in entries:
        parent = by_key.get(entry.fields.get("crossref", "").strip().lower())
        if parent is None or parent is entry:
            result.append(entry)
            continue
        fields = {name: value for name, value in entry.fields.items() if name != "crossref"}
        title = parent.fields.get("booktitle") or parent.fields.get("title")
        if title:
            fields.setdefault("booktitle", title)
        for name, value in parent.fields.items():
            if name not in ("title", "booktitle", "crossref", "author"):
                fields.setdefault(name, value)
        result.append(Entry(entry.type, entry.key, fields))
    return result
