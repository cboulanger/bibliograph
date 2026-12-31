"""Shows the manual of the installed version: contents, pages, images and search."""

from typing import Annotated

from bibliograph.plugin_api import AppVersion, Category, CurrentUser, NotFound, Permission, get
from bibliograph.plugin_api import Plugin as BasePlugin
from bibliograph.plugin_api import PluginContext as Context
from fastapi import Query as QueryParameter
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .contents import Manual, find_image
from .pages import Reader
from .search import Query, search

Language = Annotated[str, QueryParameter(pattern=r"^[a-z]{0,3}$")]
Path = Annotated[str, QueryParameter(max_length=500)]


class PageInfo(BaseModel):
    """A page in the table of contents."""

    path: str
    """Path of the file in the repository"""
    title: str
    group: str
    """Title of the group, empty for the first page"""
    category: Category | None
    """Of the plugin, if the page belongs to one"""
    parent: str
    """Path of the first page of the plugin, for its other pages, otherwise empty"""
    is_off: bool
    """Whether it describes a plugin that does not run. Only administrators see such pages"""


class Contents(BaseModel):
    """The table of contents."""

    version: AppVersion
    pages: list[PageInfo]
    """In their order"""


class HeadingInfo(BaseModel):
    """A heading of a page."""

    level: int
    text: str
    anchor: str


class PluginVersion(BaseModel):
    """The plugin that a page describes."""

    name: str
    version: str
    is_running: bool


class PageContent(BaseModel):
    """A page."""

    path: str
    title: str
    html: str
    """Without scripts, and without anything that the browser would load. See `pages.render` for its attributes"""
    headings: list[HeadingInfo]
    plugin: PluginVersion | None
    source: str
    """Address of the file at GitHub, in the installed version"""
    edit: str
    """Address to change it, or empty"""


class FoundSection(BaseModel):
    """A section that contains what was searched for."""

    path: str
    title: str
    """Title of the page"""
    group: str
    heading: str
    """Empty for the beginning of the page"""
    anchor: str
    excerpt: str


class Found(BaseModel):
    """The answer to a search."""

    words: list[str]
    """The words of the query in small letters without accents, to highlight them"""
    sections: list[FoundSection]


class Plugin(BasePlugin):
    """The server side of the manual."""

    def __init__(self, context: Context):
        super().__init__(context)
        self._reader = Reader()

    def _manual(self, user: CurrentUser, language: str) -> Manual:
        return Manual(self.context.documentation, self._reader, language, user.is_admin)

    @get("/contents", Permission.VISIT)
    def contents(self, user: CurrentUser, language: Language = "") -> Contents:
        """The version, and the pages that concern the user."""
        manual = self._manual(user, language)
        pages = [
            PageInfo(
                path=entry.path,
                title=manual.page(entry.path).title or entry.path,
                group=entry.group,
                category=entry.category,
                parent=entry.parent,
                is_off=entry.plugin is not None and not entry.plugin.is_running,
            )
            for entry in manual.entries.values()
        ]
        return Contents(version=self.context.documentation.version, pages=pages)

    @get("/page", Permission.VISIT)
    def page(self, user: CurrentUser, path: Path, language: Language = "") -> PageContent:
        """A page as HTML."""
        rendered = self._manual(user, language).render(path)
        plugin = rendered.entry.plugin
        return PageContent(
            path=path,
            title=rendered.page.title or path,
            html=rendered.html,
            headings=[HeadingInfo.model_validate(heading, from_attributes=True) for heading in rendered.page.headings],
            plugin=PluginVersion.model_validate(plugin, from_attributes=True) if plugin else None,
            source=rendered.source,
            edit=rendered.edit,
        )

    @get("/find", Permission.VISIT)
    def find(
        self, user: CurrentUser, text: Annotated[str, QueryParameter(max_length=200)], language: Language = ""
    ) -> Found:
        """Search in the pages that concern the user."""
        manual = self._manual(user, language)
        query = Query.parse(text)
        hits = search(((path, manual.page(path).sections) for path in manual.entries), query)
        sections = [
            FoundSection(
                path=hit.path,
                title=hit.section.title,
                group=manual.entries[hit.path].group,
                heading=hit.section.heading,
                anchor=hit.section.anchor,
                excerpt=hit.excerpt,
            )
            for hit in hits
        ]
        return Found(words=query.words, sections=sections)

    @get("/image", Permission.VISIT, response_class=FileResponse)
    def image(self, path: Path) -> FileResponse:
        """An image of a page."""
        found = find_image(self.context.documentation, path)
        if found is None:
            raise NotFound("There is no such image")
        file, media_type = found
        return FileResponse(file, media_type=media_type, headers={"X-Content-Type-Options": "nosniff"})
