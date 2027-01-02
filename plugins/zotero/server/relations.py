"""The statements of items in Zotero.

Zotero itself knows only "related" items. It keeps them in the property `relations` of both items. All other statements are in a
note below the item, as lines of N-Triples, so that they reach everybody who uses the library.

This module knows neither the local copy nor the web API. It reads the objects of Zotero, and says how to change them.
"""

import html
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from html.parser import HTMLParser

from bibliograph.plugin_api import (
    InvalidRequest,
    ObjectKind,
    PrivatePredicates,
    Statement,
    arrange_statements,
    parse_line,
    read_ntriples,
    write_ntriples,
)
from pydantic import ValidationError
from pyoxigraph import Literal, NamedNode, Triple
from zotero_replica import Data, Json, Rules, is_key

MARK = "bibliograph:relations"
"""The tag of the notes. It has no letters that JSON or HTML escape"""
MAX_LENGTH = 200_000
"""Letters of a note. Its web API took 300,000, but its forum names a limit of about 250,000"""

RELATED = "http://purl.org/dc/elements/1.1/relation"
SAME = "http://www.w3.org/2002/07/owl#sameAs"
REPLACES = "http://purl.org/dc/terms/replaces"
_RELATED = "dc:relation"
_SAME = "owl:sameAs"
_ZOTERO = "http://zotero.org/"
_REPLACES = "dc:replaces"
"""Zotero notes here which items were merged into this one, and finds it then by references to those"""

_TITLE = "Relations (Bibliograph)"
_EXPLANATION = "Bibliograph keeps the relations of this item in this note, and you can change them there. Please leave the lines at the end and the tag as they are."
_DAMAGED = "The note 'Relations (Bibliograph)' of this item in Zotero has lost the lines with the relations. Please restore it in Zotero, or delete it there to start again"
_SPACES = re.compile(r"(?<= ) |[^\S ]")
"""White space that the note editor of Zotero may change: all but single spaces"""
_WORD = re.compile(r"[A-Z]?[a-z]+|[A-Z]+|[0-9]+")


def is_relations_note(data: Data) -> bool:
    """Whether an object is one of these notes. Bibliograph does not show them among the notes of an item."""
    tags = data.get("tags")
    return (
        data.get("itemType") == "note"
        and bool(data.get("parentItem"))
        and isinstance(tags, list)
        and any(isinstance(each, dict) and each.get("tag") == MARK for each in tags)
    )


# The text of a note


class _Parser(HTMLParser):
    """Collects the text, the texts of the links and the entries of lists."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text = ""
        self.links: dict[str, str] = {}
        self.entries: list[str] = []
        """With the addresses of links instead of their texts"""
        self._link: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._link = dict(attrs).get("href") or None
            if self._link and self.entries:
                self.entries[-1] += self._link
        elif tag == "li":
            self.entries.append("")
        elif tag == "br":
            self.text += "\n"

    def handle_endtag(self, tag: str) -> None:
        if tag == "a":
            self._link = None

    def handle_data(self, data: str) -> None:
        self.text += data
        if self._link:
            self.links[self._link] = self.links.get(self._link, "") + data
        elif self.entries:
            self.entries[-1] += data


@dataclass(frozen=True)
class _Block:
    """The parts of a note that we write: a list for people, and the lines. Somebody can have added text between them."""

    list_start: int
    list_end: int
    """The same as `list_start` if there is no list"""
    start: int
    end: int
    lines: list[str]
    titles: dict[str, str]
    """Texts of the links in the list, by their addresses"""


def _block(note: str) -> _Block | None:
    """Find our parts, or None if the lines are not there. Users can have added something before, between and after them."""
    place = 0
    found: tuple[int, int, str] | None = None
    while (start := note.find("<pre", place)) >= 0:
        end = note.find("</pre>", start)
        if end < 0:
            break
        place = end + len("</pre>")
        is_ours = MARK in note[start:place]
        if found is None or is_ours:
            found = (start, place, _parsed(note[start:place]).text)
        if is_ours:
            break
    if found is None:
        return None
    start, place, text = found
    lines = [line.strip() for line in text.split("\n")]  # Not other line breaks, which texts can contain
    kept = [line for line in lines if line and line[0] != "#"]
    above, below = _list(note[:start], kept) or (start, start)
    return _Block(above, below, start, place, kept, _parsed(note[above:below]).links)


def _list(before: str, lines: Sequence[str]) -> tuple[int, int] | None:
    """Find our list in the text before the lines. It has at least one of their entries, or else stands right above them."""
    ours = {_plain(entry) for entry in _parsed("".join(f"<li>{each}</li>" for each in _shown(lines, {}))).entries}
    found: tuple[int, int] | None = None
    last: tuple[int, int] | None = None
    place = 0
    while (end := before.find("</ul>", place)) >= 0:
        start = before.rfind("<ul", place, end)
        place = end + len("</ul>")
        if start >= 0:
            last = (start, place)
            if any(_plain(entry) in ours for entry in _parsed(before[start:place]).entries):
                found = last
    if found is None and last and not before[last[1] :].strip():
        return last
    return found


def _plain(text: str) -> str:
    """A text without differences in white space, which the note editor of Zotero changes."""
    return " ".join(text.split())


def _parsed(text: str) -> _Parser:
    parser = _Parser()
    parser.feed(text)
    parser.close()
    return parser


def _write_note(note: str | None, lines: Sequence[str], titles: Mapping[str, str]) -> str:
    """The text of a note with other lines. Everything that users have added stays."""
    block = _block(note) if note is not None else None
    known = {**(block.titles if block else {}), **titles}
    shown = "".join(f"<li>{entry}</li>" for entry in _shown(lines, known))
    text = html.escape("\n".join([f"# {MARK}", *lines]), quote=False)
    shown, text = f"<ul>{shown}</ul>", f"<pre>{text}</pre>"
    if note is None:
        return f"<h1>{_TITLE}</h1>\n<p>{_EXPLANATION}</p>\n{shown}\n{text}"
    if block is None:
        return f"{note}\n{shown}\n{text}"
    between = note[block.list_end : block.start] or "\n"
    return f"{note[: block.list_start]}{shown}{between}{text}{note[block.end :]}"


def _lines(statement: Statement, item: str, address: Callable[[str], str]) -> list[str]:
    """The lines for one statement, with escapes for white space that the note editor of Zotero would change."""
    return [
        _SPACES.sub(lambda found: f"\\u{ord(found[0]):04X}", line) for line in write_ntriples(statement, item, address)
    ]


def _shown(lines: Iterable[str], titles: Mapping[str, str]) -> list[str]:
    """The statements for people, as HTML."""

    def value(entry: object) -> str:
        if isinstance(entry, NamedNode):
            address = html.escape(entry.value)
            title = html.escape(titles.get(entry.value) or entry.value, quote=False)
            return f'<a href="{address}">{title}</a>' if entry.value.startswith(("http://", "https://")) else title
        return html.escape(entry.value if isinstance(entry, Literal) else str(entry), quote=False)

    plain: dict[Triple, None] = {}
    named: dict[object, Triple] = {}
    rest = []
    for triple in filter(None, map(parse_line, lines)):
        if isinstance(triple.object, Triple):
            named[triple.subject] = triple.object
        else:
            rest.append(triple)
    about: dict[Triple, list[str]] = {}
    said: dict[object, list[str]] = {}
    for triple in rest:
        if triple.subject in named:
            said.setdefault(triple.subject, []).append(f"{_name(triple.predicate)}: {value(triple.object)}")
        else:
            plain[triple] = None
    for name, triple in named.items():
        plain.setdefault(triple)
        about.setdefault(triple, []).append(", ".join(said.get(name, [])))
    return [
        f"{_name(triple.predicate)}: {value(triple.object)}{f' ({details})' if details else ''}"
        for triple in plain
        for details in about.get(triple, [""])
    ]


def _name(predicate: NamedNode) -> str:
    """The words in the name of a predicate, for example `cites as evidence`."""
    local = re.split(r"[/#:]", predicate.value)[-1]
    return html.escape(" ".join(_WORD.findall(local)).lower() or predicate.value, quote=False)


def _combine(name: str, base: Data, local: Data, remote: Data) -> Json:
    """Combine the changes that two sides have made to a note, line by line."""
    if name != "note" or not is_relations_note(local) or not is_relations_note(remote):
        return None
    texts = [str(each.get("note") or "") for each in (base, local, remote)]
    blocks = [_block(text) for text in texts]
    before, mine, theirs = blocks
    if before is None or mine is None or theirs is None:
        return None
    old, here, there = set(before.lines), set(mine.lines), set(theirs.lines)
    kept = [line for line in theirs.lines if line in here or line not in old]
    kept += [line for line in mine.lines if line not in there and line not in old]
    # If one side has removed a statement, nothing can be said about it any more
    gone = _names(before.lines) - _names(kept)
    kept = [line for line in kept if line.partition(" ")[0] not in gone]
    return _write_note(texts[2], kept, {**mine.titles, **theirs.titles})


def _names(lines: Iterable[str]) -> set[str]:
    """The IDs of the statements with qualifiers, as they are written."""
    return {
        line.partition(" ")[0] for line in lines if (triple := parse_line(line)) and isinstance(triple.object, Triple)
    }


RULES = Rules(is_part=is_relations_note, combine=_combine)
"""How the local copy treats the notes"""


# Reading and writing


@dataclass(frozen=True)
class Relations:
    """The statements of an item as Zotero has them."""

    statements: list[Statement]
    is_known: bool
    """False: a note is damaged, so that some are missing"""


@dataclass
class Plan:
    """How to change the objects of Zotero, so that an item has other statements."""

    relations: Json
    """The property `relations` of the item"""
    notes: list[Data] = field(default_factory=list)
    """Notes to write. A new one has no key"""
    added: set[str] = field(default_factory=set)
    """Items that have to be related to this one too"""
    removed: set[str] = field(default_factory=set)
    """Items that must not be related to this one any more"""


class Translator:
    """Translates the statements of one library."""

    def __init__(
        self, library: str, path: str, prefix_of: Callable[[str], str | None], libraries: Callable[[], Iterable[str]]
    ):
        """
        Args:
            library: ID of the library
            path: The library in Zotero, for example `groups/7`
            prefix_of: What the addresses of items in another library begin with. None: it has no addresses
            libraries: Returns the IDs of all libraries
        """
        self._library = library
        self._own = f"http://zotero.org/{path}/items/"
        self._prefix_of = prefix_of
        self._libraries = libraries
        self._prefixes: dict[str, str] | None = None

    def address(self, item: str) -> str:
        """The address of an item that is given as `key` or `library/key`."""
        library, _, key = item.rpartition("/")
        if not library or library == self._library:
            return self._own + key
        return f"{self._prefix_of(library) or _local_prefix(library)}{key}"

    def item_at(self, iri: str) -> str | None:
        """The item with an address, or None."""
        if key := self._own_key(iri):
            return key
        if self._prefixes is None:
            others = [library for library in self._libraries() if library != self._library]
            self._prefixes = {_local_prefix(library): library for library in others}
            self._prefixes |= {prefix: library for library in others if (prefix := self._prefix_of(library))}
        for prefix, library in self._prefixes.items():
            key = iri.removeprefix(prefix)
            if key != iri and key.isascii() and key.replace("-", "").replace("_", "").isalnum() and len(key) <= 64:
                return f"{library}/{key}"
        return None

    def _own_key(self, iri: str) -> str | None:
        key = iri.removeprefix(self._own)
        return key if key != iri and is_key(key) else None

    def read(self, data: Data, notes: Sequence[Data]) -> Relations:
        """The statements of an item.

        Args:
            data: The item
            notes: Its notes with statements. Those in the trash are left out
        """
        own = _relations(data)
        related, _ = self._related(data, own)
        found = [_statement(RELATED, ObjectKind.ITEM, key) for key in related]
        is_known = True
        for note in _present(notes):
            block = _block(str(note.get("note") or ""))
            if block is None:
                is_known = False
            else:
                found += self._statements(data, block.lines)[0]
        found += [same for iri in own.get(_SAME, []) if (same := self._same(iri))]
        found += [_statement(REPLACES, ObjectKind.ITEM, key) for key in self._replaced(data, own)]
        ids: set[str] = set()
        statements = []
        for each in found:
            if not each.id or each.id not in ids:
                statements.append(each)
                ids.add(each.id)
        # What only Bibliograph itself may say does not come from there
        return Relations(arrange_statements(PrivatePredicates().public(statements), []), is_known)

    def plan(
        self,
        data: Data,
        notes: Sequence[Data],
        wanted: Sequence[Statement],
        titles: Mapping[str, str],
        removed: Sequence[Statement] = (),
    ) -> Plan:
        """How to give an item other statements.

        Args:
            data: The item as it is, or a new one with its key
            notes: Its notes with statements
            wanted: All statements that it shall have, with IDs
            titles: Titles of items in this library, by their keys
            removed: Statements that it shall not have any more. Only these are removed from `dc:replaces`, because a copy
                that was read by an earlier version of Bibliograph does not know the others

        Raises:
            InvalidRequest: If Zotero cannot store them
        """
        address = self.address(str(data["key"]))
        present_data = data
        own = _relations(data)
        before, others = self._related(data, own)
        lines: dict[str, list[str]] = {}
        related: list[str] = []
        present = {iri for iri in own.get(_SAME, []) if self._same(iri)}
        same: set[str] = set()
        replaced = self._replaced(data, own)
        gone = {each.object for each in removed if each.predicate == REPLACES}
        replaces = [key for key in replaced if key not in gone]
        is_new = "dateAdded" not in data
        for statement in wanted:
            is_plain = not statement.subject and not statement.qualifiers
            if is_plain and statement.predicate == RELATED and statement.kind is ObjectKind.ITEM:
                key = self._own_key(self.address(statement.object))
                if key:
                    related.append(key)
                    continue
            if is_plain and statement.predicate == REPLACES and statement.kind is ObjectKind.ITEM:
                key = self._own_key(self.address(statement.object))
                if key:
                    replaces.append(key)
                    continue
            if is_plain and statement.predicate == SAME and statement.kind is not ObjectKind.TEXT:
                copy = self.address(statement.object) if statement.kind is ObjectKind.ITEM else statement.object
                # A new item is a copy that is made here. Zotero's server accepts only its own addresses in this field
                if copy in present or (is_new and copy.startswith(_ZOTERO)):
                    same.add(copy)
                    continue
            try:
                written = _lines(statement, address, self.address)
            except ValueError as error:
                raise InvalidRequest(f"Zotero cannot store this relation: {error}") from error
            lines[statement.id or written[0]] = written
        if not present <= same:
            raise InvalidRequest(
                "Zotero itself notes that an item is a copy of another one. This cannot be removed here"
            )

        relations = data.get("relations")
        if same - present:
            relations = _with(data, _SAME, [*own.get(_SAME, []), *sorted(same - present)])
            data = {**data, "relations": relations}
        replaces = list(dict.fromkeys(replaces))
        if replaces != replaced:
            foreign = [each for each in own.get(_REPLACES, []) if self._own_key(each) is None]
            relations = _with(data, _REPLACES, [*foreign, *(self._own + key for key in replaces)])
            data = {**data, "relations": relations}
        plan = Plan(relations, added=set(related) - set(before), removed=set(before) - set(related))
        if plan.added or plan.removed:
            entries: list[Json] = [*others, *(self._own + key for key in dict.fromkeys(related))]
            plan.relations = _with(data, _RELATED, entries)
        # The lines can still name an item that was merged into this one
        is_moved = not set(replaced) <= set(replaces)
        plan.notes = self._plan_notes(present_data, _present(notes), lines, titles, is_moved=is_moved)
        return plan

    def _plan_notes(
        self,
        data: Data,
        notes: Sequence[Data],
        lines: dict[str, list[str]],
        titles: Mapping[str, str],
        *,
        is_moved: bool,
    ) -> list[Data]:
        """Each note keeps its statements. New ones go to the first note, or to a new one.

        Args:
            data: The item with the relations that it had
            notes: Its notes with statements
            lines: What they shall say
            titles: See `plan`
            is_moved: Whether all lines have to be written again
        """
        blocks = [_block(str(note.get("note") or "")) for note in notes]
        present: list[dict[str, list[str]]] = []
        unknown: list[list[str]] = []
        address = self.address(str(data["key"]))
        for block in blocks:
            statements, rest = self._statements(data, block.lines) if block else ([], [])
            written = [(each, _lines(each, address, self.address)) for each in statements]
            present.append({each.id or text[0]: text for each, text in written})
            unknown.append(rest)
        known = {name: text for each in reversed(present) for name, text in each.items()}
        if not is_moved and known == lines and (len(notes) != 1 or list(known) == list(lines)):
            return []
        if None in blocks:
            raise InvalidRequest(_DAMAGED)
        if data.get("parentItem") or data.get("itemType") in ("note", "attachment"):
            raise InvalidRequest("In Zotero, notes and attachments can only be related to items of the same library")
        names = {self.address(key): title for key, title in titles.items()}
        changed: list[Data] = []
        for number, note in enumerate(notes):
            mine = {
                name: text
                for name, text in lines.items()
                if name in present[number] or number == 0 and name not in known
            }
            if not is_moved and list(mine.items()) == list(present[number].items()):
                continue
            new = [line for text in mine.values() for line in text] + unknown[number]
            if new:
                text = str(note.get("note") or "")
                changed.append({**note, "note": _checked(_write_note(text, new, names), text)})
            else:
                changed.append({**note, "deleted": True})
        if not notes:
            text = _checked(_write_note(None, [line for text in lines.values() for line in text], names))
            tags: list[Json] = [{"tag": MARK}]
            changed.append({"itemType": "note", "parentItem": data["key"], "note": text, "tags": tags, "relations": {}})
        return changed

    def related_back(self, data: Data, key: str, *, is_related: bool) -> Data:
        """The other item of a relation, with or without the relation to this one."""
        address = self._own + key
        present = _relations(data).get(_RELATED, [])
        if (address in present) == is_related:
            return data
        entries: list[Json] = [each for each in present if each != address]
        return {**data, "relations": _with(data, _RELATED, [*entries, address] if is_related else entries)}

    def _related(self, data: Data, own: Mapping[str, Sequence[str]]) -> tuple[list[str], list[str]]:
        """The keys of the related items, and entries that are something else."""
        keys = []
        others = []
        for iri in own.get(_RELATED, []):
            key = self._own_key(iri)
            if key and key != data.get("key"):
                keys.append(key)
            else:
                others.append(iri)
        return list(dict.fromkeys(keys)), others

    def _replaced(self, data: Data, own: Mapping[str, Sequence[str]]) -> list[str]:
        """The keys of the items that were merged into this one."""
        keys = [key for iri in own.get(_REPLACES, []) if (key := self._own_key(iri)) and key != data.get("key")]
        return list(dict.fromkeys(keys))

    def _same(self, iri: str) -> Statement | None:
        """The statement that an item is a copy of another one."""
        item = self.item_at(iri)
        try:
            return _statement(SAME, ObjectKind.ITEM if item else ObjectKind.IRI, item or iri)
        except ValidationError:
            return None

    def _statements(self, data: Data, lines: Iterable[str]) -> tuple[list[Statement], list[str]]:
        """What lines say, and those that say nothing we know."""
        # A note keeps the address of the item from which it was copied, or that was merged into this one
        own = _relations(data)
        itself = {self.address(str(data["key"])), *own.get(_SAME, []), *own.get(_REPLACES, [])}
        read = read_ntriples(lines, itself.__contains__, self.item_at)
        return arrange_statements(read.statements, []), read.unknown


def _statement(predicate: str, kind: ObjectKind, value: str) -> Statement:
    return Statement(predicate=predicate, kind=kind, object=value)


def _local_prefix(library: str) -> str:
    """For items in libraries without addresses. Only this installation understands it, but nothing is lost."""
    return f"urn:x-bibliograph:{library}:"


def _present(notes: Sequence[Data]) -> list[Data]:
    return [note for note in notes if not note.get("deleted")]


def _relations(data: Data) -> dict[str, list[str]]:
    """The property `relations`. Zotero writes a single entry without a list."""
    value = data.get("relations")
    if not isinstance(value, dict):
        return {}
    lists = {name: each if isinstance(each, list) else [each] for name, each in value.items()}
    return {name: [each for each in entries if isinstance(each, str)] for name, entries in lists.items()}


def _with(data: Data, name: str, entries: list[Json]) -> Json:
    """The property `relations` with other entries for a predicate."""
    value = data.get("relations")
    result = {other: each for other, each in value.items() if other != name} if isinstance(value, dict) else {}
    if entries:
        result[name] = entries[0] if len(entries) == 1 else entries
    return result


def _checked(note: str, before: str = "") -> str:
    """The text of a note, unless it is too long. A long one may become shorter."""
    if len(note) > max(MAX_LENGTH, len(before)):
        raise InvalidRequest("These are more relations than a note in Zotero can hold")
    return note
