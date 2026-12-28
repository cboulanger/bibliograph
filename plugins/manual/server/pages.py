"""Reads Markdown files: their title, headings and sections, and their HTML."""

import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from bibliograph.plugin_api import REPOSITORY
from markdown_it import MarkdownIt
from markdown_it.token import Token

from .search import Section

# HTML in a file is shown as text, and links that would run a script stay text
_MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable("table")

_NOT_IN_ANCHOR = re.compile(r"[^\w\- ]")
_SCHEME = re.compile(r"[a-z][a-z0-9+.-]*:", re.IGNORECASE)
_FILE_AT_GITHUB = f"{REPOSITORY}/blob/main/"
_NOTES = ("note", "tip", "important", "warning", "caution")


@dataclass(frozen=True)
class Heading:
    """A heading of a page."""

    level: int
    text: str
    anchor: str
    """The same as at GitHub"""


@dataclass(frozen=True)
class Link:
    """A link in the list of pages."""

    path: str
    group: str
    """The heading above it"""


@dataclass(frozen=True)
class Page:
    """What is known about a file without its HTML."""

    title: str
    headings: list[Heading]
    sections: list[Section]


@dataclass(frozen=True)
class Target:
    """What a link leads to. The attributes are those of the HTML element."""

    tag: str
    attributes: dict[str, str]


def resolve(page: str, target: str) -> tuple[str, str] | None:
    """The path in the repository and the anchor that a link on a page leads to, or None if it leads elsewhere.

    Args:
        page: Path of the page with the link
        target: The link, for example `../searching.md#words`. A link to a file at GitHub leads to the same file here
    """
    address, _, anchor = target.partition("#")
    if address.startswith(_FILE_AT_GITHUB):
        return unquote(address.removeprefix(_FILE_AT_GITHUB)), unquote(anchor)
    if _SCHEME.match(address) or address.startswith("/"):
        return None
    if not address:
        return page, unquote(anchor)
    parts = list(PurePosixPath(page).parent.parts)
    for part in unquote(address).split("/"):
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    return "/".join(parts), unquote(anchor)


def read_page(text: str) -> Page:
    """Read title, headings and sections.

    Args:
        text: Content of the file
    """
    headings: list[Heading] = []
    texts: list[list[str]] = [[]]
    tokens = _MARKDOWN.parse(text)
    _mark_notes(tokens)
    for heading, token in _blocks(tokens):
        if heading is not None:
            headings.append(heading)
            texts.append([])
        elif token.type == "inline":
            texts[-1].append(_plain(token))
        elif token.type in ("fence", "code_block"):
            texts[-1].append(token.content)
    title = next((heading.text for heading in headings if heading.level == 1), "")
    # What comes before the first heading belongs to the title
    beginnings = [Heading(1, title, ""), *headings]
    sections = [
        Section.create(
            title=title,
            heading="" if heading.level == 1 else heading.text,
            anchor="" if heading.level == 1 else heading.anchor,
            text=" ".join(" ".join(parts).split()),
        )
        for heading, parts in zip(beginnings, texts, strict=True)
        if parts or heading in headings
    ]
    return Page(title, headings, sections)


def read_links(page: str, text: str, *, needs_group: bool = True) -> list[Link]:
    """The pages to which a page links in lists, in their order, with the headings of the second level above them.

    Args:
        page: Path of the page
        text: Its content
        needs_group: Whether to leave out lists before the first of these headings
    """
    links = []
    group = ""
    depth = 0
    for heading, token in _blocks(_MARKDOWN.parse(text)):
        depth += token.nesting if token.type.startswith("list_item") else 0
        if heading is not None:
            group = heading.text if heading.level == 2 else group
        elif token.type == "inline" and depth and (group or not needs_group):
            for child in token.children or []:
                resolved = resolve(page, str(child.attrs["href"])) if child.type == "link_open" else None
                if resolved:
                    links.append(Link(resolved[0], group))
    return links


def render(text: str, link: Callable[[str], Target | None], image: Callable[[str], str | None]) -> str:
    """Turn a page into HTML that contains no scripts and loads nothing.

    Headings have the attribute `data-anchor`, images `data-image` with their path, and boxes such as `> [!NOTE]`
    `data-note` with their kind.

    Args:
        text: Content of the file
        link: Returns what a link leads to. None leaves only its text
        image: Returns the path of an image in the repository. None leaves only its description
    """
    tokens = _MARKDOWN.parse(text)
    _mark_notes(tokens)
    # The anchors need the texts of the headings, which follow their opening tokens
    openings = [token for token in tokens if token.type == "heading_open"]
    headings = [heading for heading, _ in _blocks(tokens) if heading is not None]
    for opening, heading in zip(openings, headings, strict=True):
        opening.attrSet("data-anchor", heading.anchor)
    for token in tokens:
        target: Target | None = None
        for child in token.children or []:
            if child.type == "link_open":
                target = link(str(child.attrs["href"])) or Target("span", {})
                child.tag, child.attrs = target.tag, dict(target.attributes)
            elif child.type == "link_close" and target:
                child.tag = target.tag
            elif child.type == "image":
                path = image(str(child.attrs["src"]))
                if path is None:
                    child.type, child.tag = "text", ""
                else:
                    child.attrs = {"data-image": path}
    return str(_MARKDOWN.renderer.render(tokens, _MARKDOWN.options, {}))


class Reader:
    """Remembers what was read until a file changes."""

    def __init__(self) -> None:
        self._pages: dict[Path, tuple[int, Page]] = {}

    def read(self, file: Path) -> Page:
        """Title, headings and sections of a file."""
        changed = file.stat().st_mtime_ns
        known = self._pages.get(file)
        if known is None or known[0] != changed:
            known = self._pages[file] = (changed, read_page(file.read_text(encoding="utf-8")))
        return known[1]


def _blocks(tokens: Sequence[Token]) -> Iterator[tuple[Heading | None, Token]]:
    """The tokens, with the heading for those that contain the text of one."""
    used: dict[str, int] = {}
    level = 0
    for token in tokens:
        if token.type == "heading_open":
            level = int(token.tag[1:])
        elif token.type == "heading_close":
            level = 0
        if level and token.type == "inline":
            text = _plain(token)
            anchor = _NOT_IN_ANCHOR.sub("", text.lower()).replace(" ", "-")
            number = used.get(anchor, 0)
            used[anchor] = number + 1
            yield Heading(level, text, f"{anchor}-{number}" if number else anchor), token
        else:
            yield None, token


def _plain(inline: Token) -> str:
    parts = []
    for child in inline.children or []:
        if child.type in ("text", "code_inline", "image"):
            parts.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            parts.append(" ")
    return "".join(parts).strip()


def _mark_notes(tokens: Sequence[Token]) -> None:
    """Recognize quotations that GitHub shows as boxes: their first line is, for example, `[!NOTE]`."""
    for quote, paragraph, inline in zip(tokens, tokens[1:], tokens[2:], strict=False):
        children = inline.children or []
        if quote.type != "blockquote_open" or paragraph.type != "paragraph_open" or not children:
            continue
        kind = inline.content.split("\n", 1)[0].strip().lower()
        if kind in [f"[!{note}]" for note in _NOTES]:
            quote.attrSet("data-note", kind[2:-1])
            end = next((index for index, child in enumerate(children) if child.type == "softbreak"), len(children))
            inline.children = children[end + 1 :]
