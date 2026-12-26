"""BibTeX and BibLaTeX files.

What our fields cannot hold is kept in the field `extra`, one line `tex.<field>: <value in LaTeX>` for each, as Better BibTeX
does. An export writes these fields again.
"""

import re
from collections.abc import Iterator, Mapping, Sequence

from bibliograph.plugin_api import Creator, FileContent, FileFormat, Item, ItemChange, Schema, sort_text
from pydantic import ValidationError

from .bibtex_syntax import MONTHS, Entry, read_entries, with_inherited, write_entry
from .latex import from_text, is_balanced, to_text
from .names import Name, read_names, write_names
from .notes import NOTE, join, with_note

ITEM_TYPES = {
    "article": "journalArticle",
    "book": "book",
    "booklet": "book",
    "collection": "book",
    "conference": "conferencePaper",
    "dataset": "dataset",
    "electronic": "webpage",
    "inbook": "bookSection",
    "incollection": "bookSection",
    "inproceedings": "conferencePaper",
    "inreference": "encyclopediaArticle",
    "manual": "report",
    "mastersthesis": "thesis",
    "misc": "document",
    "mvbook": "book",
    "mvcollection": "book",
    "online": "webpage",
    "patent": "patent",
    "phdthesis": "thesis",
    "proceedings": "book",
    "report": "report",
    "software": "computerProgram",
    "standard": "standard",
    "techreport": "report",
    "thesis": "thesis",
    "unpublished": "manuscript",
    "video": "videoRecording",
    "www": "webpage",
}

ENTRY_TYPES = {
    "blogPost": "online",
    "book": "book",
    "bookSection": "incollection",
    "computerProgram": "software",
    "conferencePaper": "inproceedings",
    "dataset": "dataset",
    "dictionaryEntry": "incollection",
    "encyclopediaArticle": "incollection",
    "journalArticle": "article",
    "magazineArticle": "article",
    "manuscript": "unpublished",
    "newspaperArticle": "article",
    "patent": "patent",
    "report": "techreport",
    "standard": "standard",
    "thesis": "phdthesis",
    "videoRecording": "video",
    "webpage": "online",
}
"""For export. All others are `misc`"""

FIELDS = {
    "abstract": ("abstractNote",),
    "address": ("place",),
    "booktitle": ("publicationTitle",),
    "eventtitle": ("conferenceName", "meetingName"),
    "institution": ("publisher",),
    "journal": ("publicationTitle",),
    "journaltitle": ("publicationTitle",),
    "langid": ("language",),
    "location": ("place",),
    "number": ("issue", "number", "seriesNumber"),
    "origdate": ("originalDate",),
    "origlocation": ("originalPlace",),
    "origpublisher": ("originalPublisher",),
    "school": ("publisher",),
    "series": ("series", "seriesTitle"),
    "type": ("type",),
    "urldate": ("accessDate",),
    "venue": ("eventPlace",),
    "version": ("versionNumber",),
}
"""Our fields by the names in BibTeX. The first one that the type has is used. Other fields have the same name"""

PUBLISHERS = {"phdthesis": "school", "mastersthesis": "school", "techreport": "institution", "report": "institution"}

NOT_LATEX = frozenset({"url", "doi", "eprint", "file", "isbn", "issn", "urldate"})
TITLES = frozenset({"title", "booktitle", "shorttitle"})

EXTRA = "extra"
_KEPT = re.compile(r"tex\.(\S{1,100}?): (.*)")
_REFERENCE_TYPE = "referencetype"
_ISO_DATE = re.compile(r"(\d{4})(?:-(\d\d))?(?:-(\d\d))?")
_KEY = re.compile(r"[^\s,{}()=\"#%~\\']{1,200}")
_MONTH_NAMES = (
    *("january", "february", "march", "april", "may", "june"),
    *("july", "august", "september", "october", "november", "december"),
)


class BibTeX(FileFormat):
    """See the description of the module."""

    id = "bibtex"
    label = "BibTeX"
    extensions = (".bib", ".bibtex")
    media_type = "application/x-bibtex"

    def recognizes(self, text: str) -> bool:
        """Whether there is an entry."""
        return bool(read_entries(text[:20_000])[0])

    def read(self, text: str, schema: Schema) -> FileContent:
        """Read all entries."""
        entries, problems = read_entries(text)
        items = []
        for entry in with_inherited(entries):
            try:
                items += _Reader(entry, schema, problems).items()
            except ValidationError as error:
                problems.append(f"{entry.key or entry.type}: {error.errors()[0]['msg']}")
        return FileContent(items=items, problems=problems)

    def write(self, items: Sequence[Item], schema: Schema, notes: Mapping[str, Sequence[str]], library: str) -> str:
        """Write all items, each with a key of its own."""
        used: set[str] = set()
        entries = [_Writer(item, schema, notes.get(item.key, ())).entry(used) for item in items]
        return "".join(f"{write_entry(entry)}\n\n" for entry in entries)


class _Reader:
    """Turns an entry into an item."""

    def __init__(self, entry: Entry, schema: Schema, problems: list[str]):
        self._entry = entry
        self._schema = schema
        self._problems = problems
        self._type = self._item_type()
        self._info = schema.types[self._type]
        self._names = {name.lower(): name for name in self._info.fields}
        self._roles = {role.lower(): role for role in self._info.creators}
        self._fields: dict[str, str] = {}
        self._creators: list[Creator] = []
        self._tags: list[str] = []
        self._notes: list[str] = []
        self._kept: list[tuple[str, str]] = []
        self._annotations: list[str] = []

    def items(self) -> list[ItemChange]:
        """The new item with its note."""
        return with_note(self._item(), join(self._annotations), self._schema)

    def _item(self) -> ItemChange:
        values = self._entry.fields
        if self._entry.type != ENTRY_TYPES.get(self._type, "misc"):
            self._keep(_REFERENCE_TYPE, self._entry.type)
        if self._entry.key:
            self._set("citationKey", self._entry.key)
        self._read_date()
        for name, latex in values.items():
            if name in ("year", "month", "day", "date"):
                continue
            if not self._read_field(name, latex):
                self._keep(name, latex)
        self._store_extra()
        return ItemChange(type=self._type, fields=self._fields, creators=self._creators, tags=self._tags)

    def _item_type(self) -> str:
        wanted = ITEM_TYPES.get(self._entry.type, "document")
        # A library of another system can have fewer types
        fitting = [wanted, "document", "book", *(name for name, info in self._schema.types.items() if info.creators)]
        return next(name for name in fitting if name in self._schema.types)

    def _read_field(self, name: str, latex: str) -> bool:
        if name in ("author", *self._roles):
            role = self._roles.get(name) or next(iter(self._info.creators))
            names = read_names(latex)
            self._creators += [Creator(role=role, family=each.family, given=each.given) for each in names]
            return bool(names)
        if name == "editor":
            return False  # The type has no such role
        text = _verbatim(latex) if name in NOT_LATEX else to_text(latex)
        if not text:
            return True
        if name == "keywords":
            self._tags += [tag.strip() for tag in text.split(";" if ";" in text else ",") if tag.strip()]
            return True
        if name in ("annote", "annotation") and NOTE in self._schema.types:
            self._annotations.append(text)
            return True
        if name == "note":
            self._notes.append(text)
            return True
        if name == "pages":
            text = text.replace("–", "-")
        for base in FIELDS.get(name, (name,)):
            field = self._schema.field_for(self._type, base)
            if field and field not in self._fields:
                self._fields[field] = text
                return True
        return self._set(self._names.get(name, ""), text)

    def _set(self, field: str, text: str) -> bool:
        if field not in self._info.fields or field in self._fields or field == EXTRA:
            return False
        self._fields[field] = text
        return True

    def _keep(self, name: str, latex: str) -> None:
        if latex.strip():
            self._kept.append((name, " ".join(latex.split())))

    def _read_date(self) -> None:
        values = self._entry.fields
        field = self._schema.field_for(self._type, "date")
        left = [name for name in ("date", "year", "month", "day") if values.get(name)]
        date = to_text(values.get("date", "")).replace("–", "-")
        if date:
            left = [name for name in left if name != "date" and not (name == "year" and date.startswith(values[name]))]
        else:
            date = to_text(values.get("year", ""))
            if date:
                left.remove("year")
                if _ISO_DATE.fullmatch(date) and len(date) == 4 and (month := _month(values)):
                    date = f"{date}-{month}"
                    left = []
        if date and field:
            self._fields[field] = date
        elif date:
            self._keep("date", date)
        for name in left:
            self._keep(name, values[name])

    def _store_extra(self) -> None:
        if not self._notes and not self._kept:
            return
        if EXTRA in self._info.fields:
            lines = [*self._notes, *(f"tex.{name}: {latex}" for name, latex in self._kept)]
            self._fields[EXTRA] = "\n".join(lines)
            return
        lost = [*(["note"] if self._notes else []), *(name for name, _ in self._kept if name != _REFERENCE_TYPE)]
        if lost:
            self._problems.append(f"{self._entry.key}: the library has no fields for {', '.join(lost)}")


class _Writer:
    """Turns an item into an entry."""

    def __init__(self, item: Item, schema: Schema, notes: Sequence[str]):
        self._item = item
        self._annotation = join(notes)
        self._schema = schema
        lines = item.fields.get(EXTRA, "").split("\n")
        kept = [_KEPT.fullmatch(line) for line in lines]
        self._kept = {found[1].lower(): found[2] for found in kept if found}
        self._notes = [line for line, found in zip(lines, kept, strict=True) if not found and line.strip()]
        self._type = ENTRY_TYPES.get(item.type, "misc")
        original = self._kept.pop(_REFERENCE_TYPE, "").lower()
        # Unless the user has changed the type
        if original.isascii() and original.isalpha() and ITEM_TYPES.get(original, "document") == item.type:
            self._type = original

    def entry(self, used: set[str]) -> Entry:
        """The entry. Its key is added to those that are used."""
        entry = Entry(self._type, self._key(used))
        fields = entry.fields
        for name, value in self._values():
            if value:
                fields.setdefault(name, value)
        for name, latex in self._kept.items():
            if is_balanced(latex) and _KEY.fullmatch(name):
                fields.setdefault(name, latex)
        return entry

    def _values(self) -> Iterator[tuple[str, str]]:
        info = self._schema.types.get(self._item.type)
        main_role = next(iter(info.creators), "") if info else ""
        by_role: dict[str, list[Name]] = {}
        for creator in self._item.creators:
            by_role.setdefault(creator.role, []).append(Name(creator.family, creator.given))
        for role, names in by_role.items():
            yield "author" if role == main_role else role.lower(), write_names(names)
        used: set[str] = set()
        date = self._schema.field_for(self._item.type, "date")
        for field, text in self._item.fields.items():
            if field in (EXTRA, "citationKey"):
                continue
            if field == date:
                yield from _write_date(text)
                continue
            name = self._field_name(field)
            if name in used:
                name = field.lower()
            used.add(name)
            yield name, _write_value(name, text)
        yield "keywords", from_text(_join_tags(self._item.tags))
        yield "note", from_text("\n".join(self._notes))
        yield "annote", from_text(self._annotation)

    def _field_name(self, field: str) -> str:
        info = self._schema.fields.get(field)
        match (info.base if info else None) or field:
            case "publicationTitle":
                return "journal" if self._type == "article" else "booktitle"
            case "publisher":
                return PUBLISHERS.get(self._type, "publisher")
            case "place":
                return "address"
            case "abstractNote":
                return "abstract"
            case "accessDate":
                return "urldate"
            case "conferenceName" | "meetingName":
                return "eventtitle"
            case "issue":
                return "number"
            case "seriesNumber":
                other = {"issue", self._schema.field_for(self._item.type, "number")}
                return "seriesnumber" if other & set(self._schema.types[self._item.type].fields) else "number"
            case "seriesTitle":
                return "series" if "series" not in self._item.fields else "seriestitle"
            case ("title" | "number" | "type") as base:
                return base
            case _:
                return field.lower()

    def _key(self, used: set[str]) -> str:
        key = self._item.fields.get("citationKey", "")
        if not _KEY.fullmatch(key):
            title = self._item.fields.get(self._schema.field_for(self._item.type, "title") or "", "")
            date = self._item.fields.get(self._schema.field_for(self._item.type, "date") or "", "")
            words = [_letters(word) for word in title.split()]
            family = _letters(self._item.creators[0].family) if self._item.creators else ""
            found = re.search(r"\d{4}", date)
            key = f"{family}{found.group() if found else ''}{next((word for word in words if len(word) > 3), '')}"
            key = key or self._item.key
        # BibTeX does not distinguish upper and lower case
        unique, number = key, 1
        while unique.lower() in used:
            number += 1
            unique = f"{key}-{number}"
        used.add(unique.lower())
        return unique


def _verbatim(latex: str) -> str:
    """Addresses and numbers, in which only a few characters are escaped."""
    text = latex.replace("\\textasciitilde{}", "~").replace("\\url{", "")
    for character in "&%$#_~":
        text = text.replace(f"\\{character}", character)
    return "".join(character for character in text if character not in "{}").strip()


def _write_value(name: str, text: str) -> str:
    if name in NOT_LATEX:
        return "".join({"{": "%7B", "}": "%7D"}.get(character, character) for character in text)
    if name == "pages":
        return from_text(text).replace("-{}-", "--") if "--" in text else from_text(text).replace("-", "--")
    if name in TITLES:
        return " ".join(_protected(word, index == 0) for index, word in enumerate(text.split(" ")))
    return from_text(text)


def _protected(word: str, is_first: bool) -> str:
    """A word of a title. Braces keep BibTeX styles from changing upper case into lower case."""
    escaped = from_text(word)
    letters = [character for character in word if character.isalpha()]
    return f"{{{escaped}}}" if any(letter.isupper() for letter in letters[int(is_first) :]) else escaped


def _write_date(text: str) -> Iterator[tuple[str, str]]:
    found = _ISO_DATE.fullmatch(text)
    if found is None or (found[2] and not 1 <= int(found[2]) <= 12):
        yield "year", from_text(text)
        return
    yield "year", found[1]
    if found[2]:
        yield "month", MONTHS[int(found[2]) - 1]
    if found[3]:
        yield "day", str(int(found[3]))


def _month(values: Mapping[str, str]) -> str | None:
    """Month and day as `05` or `05-01`, or None if there is anything else."""
    words = to_text(values.get("month", "")).lower().replace(".", " ").replace(",", " ").split()
    day = to_text(values.get("day", ""))
    if len(words) == 2 and not day:
        # For example `month = "5~" # may`
        words, days = [word for word in words if not word.isdigit()], [word for word in words if word.isdigit()]
        day = next(iter(days), "")
    if len(words) != 1:
        return None
    [word] = words
    number = int(word) if word.isdecimal() and len(word) < 3 else 0
    for index, name in enumerate(_MONTH_NAMES, 1):
        if word == name or word in (name[:3], name[:4]):
            number = index
    if not 1 <= number <= 12:
        return None
    if not day:
        return f"{number:02}"
    if not day.isdecimal() or len(day) > 2 or not 1 <= int(day) <= 31:
        return None
    return f"{number:02}-{int(day):02}"


def _join_tags(tags: Sequence[str]) -> str:
    if not any("," in tag for tag in tags):
        return ", ".join(tags)
    return "".join(f"{tag}; " for tag in tags).strip()


def _letters(text: str) -> str:
    return "".join(character for character in sort_text(text) if character.isascii() and character.isalnum())
