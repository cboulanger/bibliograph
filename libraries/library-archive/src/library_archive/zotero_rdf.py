"""Writes a library as "Zotero RDF", so that Zotero can import it.

The form is what Zotero's translators "Zotero RDF" and "RDF" write and read, of October 2026. It is never read here.
"""

import json
import re
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO
from urllib.parse import quote
from xml.sax.saxutils import escape, quoteattr

from . import layout
from .model import Creator, Folder, Item, folder_from_json, item_from_json

NAMESPACES = {
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "z": "http://www.zotero.org/namespaces/export#",
    "bib": "http://purl.org/net/biblio#",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "prism": "http://prismstandard.org/namespaces/1.2/basic/",
    "foaf": "http://xmlns.com/foaf/0.1/",
    "vcard": "http://nwalsh.com/rdf/vCard#",
    "link": "http://purl.org/rss/1.0/modules/link/",
}
RELATED = "http://purl.org/dc/elements/1.1/relation"
"""The only relation that the format has. Zotero writes it, but its importer ignores it"""

# Class of an item, and class of what contains it. Types that are missing have none
TYPES = {
    "artwork": ("bib:Illustration", ""),
    "attachment": ("z:Attachment", ""),
    "audioRecording": ("bib:Recording", ""),
    "bill": ("bib:Legislation", ""),
    "blogPost": ("bib:Document", "z:Blog"),
    "book": ("bib:Book", ""),
    "bookSection": ("bib:BookSection", "bib:Book"),
    "case": ("bib:Document", "bib:CourtReporter"),
    "computerProgram": ("bib:Data", ""),
    "conferencePaper": ("", "bib:Journal"),
    "dictionaryEntry": ("", "bib:Book"),
    "email": ("bib:Letter", ""),
    "encyclopediaArticle": ("", "bib:Book"),
    "film": ("bib:MotionPicture", ""),
    "forumPost": ("bib:Document", "z:Forum"),
    "hearing": ("bib:Report", ""),
    "instantMessage": ("bib:Letter", ""),
    "interview": ("bib:Interview", ""),
    "journalArticle": ("bib:Article", "bib:Journal"),
    "letter": ("bib:Letter", ""),
    "magazineArticle": ("bib:Article", "bib:Periodical"),
    "manuscript": ("bib:Manuscript", ""),
    "map": ("bib:Image", ""),
    "newspaperArticle": ("bib:Article", "bib:Newspaper"),
    "note": ("bib:Memo", ""),
    "patent": ("bib:Patent", ""),
    "podcast": ("bib:Recording", ""),
    "presentation": ("bib:ConferenceProceedings", ""),
    "radioBroadcast": ("bib:Recording", ""),
    "report": ("bib:Report", ""),
    "statute": ("bib:Legislation", ""),
    "thesis": ("bib:Thesis", ""),
    "tvBroadcast": ("bib:Recording", ""),
    "videoRecording": ("bib:Recording", ""),
    "webpage": ("bib:Document", "z:Website"),
}

# Property of the item, by the general name of the field. Fields that are nowhere here become `z:<name>`
OF_ITEM = {
    "title": "dc:title",
    "source": "dc:source",
    "rights": "dc:rights",
    "edition": "prism:edition",
    "versionNumber": "prism:edition",
    "date": "dc:date",
    "accessDate": "dcterms:dateSubmitted",
    "pages": "bib:pages",
    "extra": "dc:description",
    "abstractNote": "dcterms:abstract",
    "archiveLocation": "dc:coverage",
    "note": "rdf:value",
}
# Property of what contains the item, or of the item itself, and what precedes the value
OF_CONTAINER = {
    "ISSN": ("dc:identifier", "ISSN "),
    "ISBN": ("dc:identifier", "ISBN "),
    "DOI": ("dc:identifier", "DOI "),
    "publicationTitle": ("dc:title", ""),
    "reporter": ("dc:title", ""),
    "journalAbbreviation": ("dcterms:alternative", ""),
    "volume": ("prism:volume", ""),
    "issue": ("prism:number", ""),
    "number": ("prism:number", ""),
}
OF_SERIES = {
    "series": "dc:title",
    "seriesTitle": "dcterms:alternative",
    "seriesText": "dc:description",
    "seriesNumber": "dc:identifier",
}
ELSEWHERE = {"section", "publisher", "place", "url", "callNumber", "conferenceName", "filename"}
"""Fields with an object of their own"""

LINK_MODES = {True: "0", False: "3"}
"""Zotero's numbers for a stored file, and for a link to an address"""

# XML cannot contain these characters, not even as references
_FORBIDDEN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9]*")


@dataclass
class _Overview:
    """What has to be known about all items before the first one can be written."""

    shown: set[str] = field(default_factory=set)
    """Items that are not in the trash, nor below one that is"""
    children: defaultdict[str, list[tuple[str, str]]] = field(default_factory=lambda: defaultdict(list))
    """Type and key of notes and attachments"""
    members: defaultdict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    """Items by their folders"""


def write_rdf(target: Path, folders: Path, items: Path, general_fields: Mapping[str, str]) -> None:
    """Write the file for Zotero.

    Args:
        target: File to write
        folders: Lines with the folders of the archive
        items: Lines with its items
        general_fields: See `ArchiveWriter`
    """
    overview = _Overview()
    for item in _items(items):
        if item.trashed or (item.parent and item.parent not in overview.shown):
            continue
        overview.shown.add(item.key)
        if item.parent:
            overview.children[item.parent].append((item.type, item.key))
        for folder in item.folders:
            overview.members[folder].append(item.key)
    with target.open("w", encoding="utf-8", newline="\n") as file:
        file.write('<?xml version="1.0" encoding="UTF-8"?>\n<rdf:RDF')
        for prefix, address in NAMESPACES.items():
            file.write(f"\n    xmlns:{prefix}={quoteattr(address)}")
        file.write(">\n")
        for item in _items(items):
            if item.key in overview.shown:
                _Writer(file, item, overview, general_fields).write()
        _write_folders(file, folders, overview)
        file.write("</rdf:RDF>\n")


def _items(path: Path) -> Iterator[Item]:
    with path.open(encoding="utf-8", newline="\n") as lines:
        yield from (item_from_json(json.loads(line)) for line in lines)


def _write_folders(file: IO[str], path: Path, overview: _Overview) -> None:
    with path.open(encoding="utf-8", newline="\n") as lines:
        folders: list[Folder] = [folder_from_json(json.loads(line)) for line in lines]
    below = defaultdict(list)
    for folder in folders:
        below[folder.parent].append(folder.key)
    for folder in folders:
        parts = [f"#collection_{key}" for key in below[folder.key]]
        parts += [_address(key) for key in overview.members[folder.key]]
        content = _property("dc:title", folder.name) + "".join(_link("dcterms:hasPart", part) for part in parts)
        file.write(f"<z:Collection rdf:about={quoteattr(f'#collection_{folder.key}')}>{content}</z:Collection>\n")


class _Writer:
    """Writes one item."""

    def __init__(self, file: IO[str], item: Item, overview: _Overview, general_fields: Mapping[str, str]):
        self._file = file
        self._item = item
        self._overview = overview
        # Zotero's importer knows only the general names
        self._fields = {general_fields.get(name, name): text for name, text in item.fields.items() if text}
        self._names = dict(OF_ITEM)
        if "edition" in self._fields:
            # Both have the same property, and the importer would mix them up
            self._names["versionNumber"] = "z:versionNumber"

    def write(self) -> None:
        kind, container = TYPES.get(self._item.type, ("", ""))
        name = kind or "rdf:Description"
        content = "\n    ".join([_property("z:itemType", self._item.type), *self._properties(container)])
        self._file.write(f"<{name} rdf:about={quoteattr(_address(self._item.key))}>\n    {content}\n</{name}>\n")

    def _properties(self, container: str) -> Iterator[str]:
        item, fields = self._item, self._fields
        yield from self._contained_in(container)
        yield from self._publisher()
        yield from _creators(item.creators)
        for kind, key in self._overview.children[item.key]:
            yield _link("dcterms:isReferencedBy" if kind == "note" else "link:link", _address(key))
        if item.type == "attachment":
            yield from self._file_of_attachment()
        for statement in item.statements:
            if isinstance(statement, dict) and statement.get("predicate") == RELATED:
                other = statement.get("object")
                # The subject is missing or empty if it is the item itself
                if not statement.get("subject") and statement.get("kind") == "item" and other in self._overview.shown:
                    yield _link("dc:relation", _address(str(other)))
        for tag in item.tags:
            yield _property("dc:subject", tag)
        if "url" in fields:
            yield f"<dc:identifier><dcterms:URI>{_property('rdf:value', fields['url'])}</dcterms:URI></dc:identifier>"
        if "callNumber" in fields:
            yield f"<dc:subject><dcterms:LCC>{_property('rdf:value', fields['callNumber'])}</dcterms:LCC></dc:subject>"
        if "conferenceName" in fields:
            title = _property("dc:title", fields["conferenceName"])
            yield f"<bib:presentedAt><bib:Conference>{title}</bib:Conference></bib:presentedAt>"
        for name, text in fields.items():
            if name in self._names:
                yield _property(self._names[name], text)
            elif name not in OF_CONTAINER.keys() | OF_SERIES.keys() | ELSEWHERE and _NAME.fullmatch(name):
                yield _property(f"z:{name}", text)

    def _contained_in(self, container: str) -> Iterator[str]:
        """The section, the journal or book, and the series. Each contains the next one, if it is there."""
        fields = self._fields
        # Without a container, this is the title of a session or programme, which must not replace that of the item
        names = OF_CONTAINER if container else OF_CONTAINER | {"publicationTitle": ("prism:publicationName", "")}
        of_container = [
            _property(name, prefix + fields[each]) for each, (name, prefix) in names.items() if each in fields
        ]
        of_series = "".join(_property(name, fields[each]) for each, name in OF_SERIES.items() if each in fields)
        series = f"<dcterms:isPartOf><bib:Series>{of_series}</bib:Series></dcterms:isPartOf>" if of_series else ""
        if container:
            content = "".join(of_container)
            inner = f"<dcterms:isPartOf><{container}>{content}{series}</{container}></dcterms:isPartOf>"
        else:
            yield from of_container
            if series:
                yield series
            inner = ""
        if "section" in fields:
            title = _property("dc:title", fields["section"])
            yield f"<dcterms:isPartOf><bib:Part>{title}{inner}</bib:Part></dcterms:isPartOf>"
        elif inner:
            yield inner

    def _publisher(self) -> Iterator[str]:
        place, name = self._fields.get("place"), self._fields.get("publisher")
        if place or name:
            content = ""
            if place:
                locality = _property("vcard:locality", place)
                content = f"<vcard:adr><vcard:Address>{locality}</vcard:Address></vcard:adr>"
            content += _property("foaf:name", name) if name else ""
            yield f"<dc:publisher><foaf:Organization>{content}</foaf:Organization></dc:publisher>"

    def _file_of_attachment(self) -> Iterator[str]:
        file = self._item.file
        yield _property("z:linkMode", LINK_MODES[file is not None])
        if file:
            # Zotero reads it as an address, so a name with `#` or `%` would not be found
            yield _link("z:path", quote(layout.file_path(self._item.key, file)))
            yield _property("link:type", file.media_type)


def _creators(creators: list[Creator]) -> Iterator[str]:
    by_role: defaultdict[str, str] = defaultdict(str)
    for creator in creators:
        given = _property("foaf:givenName", creator.given) if creator.given else ""
        person = f"<foaf:Person>{_property('foaf:surname', creator.family)}{given}</foaf:Person>"
        by_role[creator.role] += f"<rdf:li>{person}</rdf:li>"
    for role, persons in by_role.items():
        if _NAME.fullmatch(role):
            prefix = "bib" if role in ("author", "editor", "contributor") else "z"
            yield f"<{prefix}:{role}s><rdf:Seq>{persons}</rdf:Seq></{prefix}:{role}s>"


def _address(key: str) -> str:
    return f"#item_{key}"


def _property(name: str, text: str) -> str:
    return f"<{name}>{escape(_FORBIDDEN.sub('', text))}</{name}>"


def _link(name: str, address: str) -> str:
    return f"<{name} rdf:resource={quoteattr(address)}/>"
