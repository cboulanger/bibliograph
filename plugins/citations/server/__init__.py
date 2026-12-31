"""Formats items as bibliographies and as references in a text, with styles of the Citation Style Language (CSL)."""

import threading
from collections.abc import Mapping
from pathlib import Path

from bibliograph.plugin_api import CurrentUser, InvalidRequest, LibraryStore, Permission, get, on_start, post
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field

from .convert import convert
from .engine import Style

STYLES = Path(__file__).parent / "styles"
MAX_ITEMS = 100
"""Much more would take too long, because some styles compare all items with each other"""
NOT_CITED = ("note", "attachment", "annotation")


class StyleInfo(BaseModel):
    """A citation style."""

    id: str
    title: str


class Request(BaseModel):
    """What to format."""

    style: str
    items: list[str] = Field(max_length=MAX_ITEMS)
    """Keys of the items"""
    language: str = Field(default="en", pattern="^[a-z]{2}$")
    """Of the words that the style adds. Some styles are made for one language"""


class FormattedItem(BaseModel):
    """What the style makes of an item."""

    key: str
    html: str
    """Entry of the bibliography. The only tags come from the style, and from `<i>`, `<b>`, `<sub>` and `<sup>` in titles"""
    text: str
    citation_html: str
    """Reference in the text"""
    citation_text: str


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @on_start
    def read_styles(self) -> None:
        """Styles of the installation are in the data directory. They replace those with the same name."""
        own = self.context.directory / "styles"
        own.mkdir(exist_ok=True)
        self._lock = threading.Lock()
        self._files: Mapping[str, Path] = {
            file.stem: file for directory in (STYLES, own) for file in sorted(directory.glob("*.csl"))
        }
        self._styles: dict[str, Style | None] = {}

    def _style(self, name: str) -> Style | None:
        """A style by its ID, or None if there is none that works."""
        with self._lock:
            if name not in self._styles and name in self._files:
                try:
                    self._styles[name] = Style(self._files[name])
                except ValueError as error:
                    self.context.logger.warning("A citation style is left out: %s", error)
                    self._styles[name] = None
            return self._styles.get(name)

    @get("/styles", Permission.VISIT)
    def list_styles(self) -> list[StyleInfo]:
        """All styles, sorted by title."""
        styles = [style for name in self._files if (style := self._style(name))]
        return sorted(
            (StyleInfo(id=style.id, title=style.title) for style in styles), key=lambda style: style.title.casefold()
        )

    @post("/libraries/{library}/citations", Permission.VISIT)
    def format_items(self, library: str, request: Request, user: CurrentUser) -> list[FormattedItem]:
        """Format items, in the order that the style wants. Notes and attachments are left out."""
        style = self._style(request.style)
        if style is None:
            raise InvalidRequest(f"There is no style '{request.style}'")
        content = self.context.service(LibraryStore).open(library, user)
        items = [item for item in content.get(list(dict.fromkeys(request.items))) if item.type not in NOT_CITED]
        # The engine changes the case of IDs, and the keys of some libraries differ only in it
        entries = style.format(
            [convert(item, content.schema, f"i{n}") for n, item in enumerate(items)], request.language
        )
        return [
            FormattedItem(
                key=items[int(entry.id[1:])].key,
                html=entry.html,
                text=entry.text,
                citation_html=entry.citation_html,
                citation_text=entry.citation_text,
            )
            for entry in entries
        ]
