"""Formats citations with the library citeproc-py."""

import io
import threading
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

from bibliograph.plugin_api import CslItem, CslValue
from citeproc import LOCALES_PATH, Citation, CitationItem, CitationStylesBibliography, CitationStylesStyle, formatter
from citeproc.source.json import CiteProcJSON
from lxml import etree

from .adaptations import prepare, quotes_contain_punctuation, set_language

NAMESPACE = "{http://purl.org/net/xbiblio/csl}"
DEFAULT_LOCALE = "en-US"
LOCALES = {"de": "de-DE", "en": DEFAULT_LOCALE}
# The library does not escape what comes from the items. So these characters take the place of those with a meaning in HTML
_CHARACTERS = {"&": "\ue000", "<": "\ue001", ">": "\ue002"}
_ESCAPED = {"\ue000": "&amp;", "\ue001": "&lt;", "\ue002": "&gt;"}
# What Zotero allows in titles
_TAGS = {
    f"\ue001{slash}{tag}\ue002": chr(0xE010 + number)
    for number, (tag, slash) in enumerate((tag, slash) for tag in ("i", "b", "sub", "sup") for slash in ("", "/"))
}
_TAGS_BACK = {mark: tag.replace("\ue001", "<").replace("\ue002", ">") for tag, mark in _TAGS.items()}
_PRIVATE = range(0xE000, 0xE020)


@dataclass(frozen=True)
class Entry:
    """What a style makes of one item."""

    id: str
    html: str
    """Only with harmless tags: everything from the item is escaped"""
    text: str
    citation_html: str
    """The reference in the text, for example `(Smith 2001)`"""
    citation_text: str


class Style:
    """A citation style. The same object can be used from any thread, but works for only one at a time."""

    def __init__(self, path: Path):
        """
        Raises:
            ValueError: If the file is not an independent style
        """
        self.id = path.stem
        self._lock = threading.Lock()
        self._styles: dict[str, CitationStylesStyle] = {}
        try:
            root = etree.parse(path, etree.XMLParser(resolve_entities=False, no_network=True)).getroot()
        except (OSError, etree.XMLSyntaxError) as error:
            raise ValueError(f"{path.name} cannot be read: {error}") from error
        title = root.findtext(f"{NAMESPACE}info/{NAMESPACE}title")
        if root.tag != f"{NAMESPACE}style" or not title or root.find(f"{NAMESPACE}citation") is None:
            raise ValueError(f"{path.name} is not a style, or depends on another one")
        self.title = " ".join(title.split())
        self._own_locale: str | None = root.get("default-locale")
        self._root = root
        prepare(root)
        self._source = etree.tostring(root)

    def format(self, items: Sequence[CslItem], language: str) -> list[Entry]:
        """Format items in the order of the style.

        Args:
            items: IDs must be different, also without regard to case
            language: `de` or `en`. Styles for one language ignore it
        """
        if not items:
            return []
        with self._lock, warnings.catch_warnings():
            # The engine warns of everything that it does not know in a style
            warnings.simplefilter("ignore")
            locale = self._own_locale or LOCALES.get(language, DEFAULT_LOCALE)
            set_language(locale[:2])
            style = self._load(locale)
            # Without a language, the engine takes a title for English, and starts its words with capital letters
            known: list[CslItem] = [{"language": locale[:2], **item} for item in items]
            source = CiteProcJSON([{name: _marked(value) for name, value in item.items()} for item in known])
            bibliography = CitationStylesBibliography(style, source, formatter.html)
            # Each on its own, because the user wants to insert them one by one
            citations = [Citation([CitationItem(str(item["id"]))]) for item in items]
            for citation in citations:
                bibliography.register(citation)
            if style.has_bibliography():
                bibliography.sort()
            in_text = {
                citation.cites[0].key: self._tidy(bibliography.cite(citation, lambda item: None), locale)
                for citation in citations
            }
            keys = list(bibliography.keys)
            entries = (
                [self._tidy(entry, locale) for entry in bibliography.bibliography()] if style.has_bibliography() else []
            )
        shown = entries or [in_text[key] for key in keys]
        return [
            Entry(key, entry, plain_text(entry), in_text[key], plain_text(in_text[key]))
            for key, entry in zip(keys, shown, strict=True)
        ]

    def _tidy(self, text: str, locale: str) -> str:
        """The HTML with escaped texts, and with the punctuation in its right place."""
        text = " ".join(str(text).split())
        if quotes_contain_punctuation(self._root, locale):
            for mark in (".", ","):
                text = text.replace(f"”{mark}", f"{mark}”")
        for end in ("?", "!", "."):
            text = text.replace(f"{end}.”", f"{end}”")
        # Around parts that are missing. Titles can contain an ellipsis with spaces
        if ". . ." not in text:
            text = text.replace(". . ", ". ")
        return _replaced(_replaced(text, _TAGS_BACK), _ESCAPED)

    def _load(self, locale: str) -> CitationStylesStyle:
        if locale not in self._styles:
            known = (Path(LOCALES_PATH) / f"locales-{locale}.xml").exists()
            self._styles[locale] = CitationStylesStyle(
                io.BytesIO(self._source), locale=locale if known else DEFAULT_LOCALE, validate=False
            )
        return self._styles[locale]


def _marked(value: CslValue) -> CslValue:
    """The value with other characters in place of those that have a meaning in HTML."""
    if isinstance(value, list):
        return [{part: _mark(text) for part, text in name.items()} for name in value]
    if isinstance(value, dict):
        return {part: _mark(inner) if isinstance(inner, str) else inner for part, inner in value.items()}
    return _mark(value)


def _mark(text: str) -> str:
    text = "".join(character for character in text if ord(character) not in _PRIVATE)
    return _replaced(_replaced(text, _CHARACTERS), _TAGS)


def _replaced(text: str, replacements: Mapping[str, str]) -> str:
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def plain_text(source: str) -> str:
    """The text without tags."""
    parser = _Text()
    parser.feed(source)
    parser.close()
    return "".join(parser.parts)
