"""Which pages the manual has for a user, and in which order.

The file `docs/user-manual/index.md` decides about both: its headings are the groups, and the links in its lists are the
pages. The link to the list of all plugins stands for the pages of the plugins. These are the files in the directory `docs` of a
plugin, or its README if there are none.
"""

import re
from dataclasses import dataclass, field
from urllib.parse import quote

from bibliograph.plugin_api import README, REPOSITORY, Category, Documentation, DocumentedPlugin, NotFound

from .pages import Page, Reader, Target, read_links, render, resolve

START = "docs/user-manual/index.md"
PLUGINS = f"plugins/{README}"
FOR_USERS = "docs/user-manual/"
FOR_ADMINISTRATORS = "docs/administration/"

IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
"""Types of images. SVG is missing, because it can contain scripts"""

_IMAGE_OF_PLUGIN = re.compile(r"plugins/[a-z][a-z0-9_]*/(images|docs)/")
_TRANSLATION = re.compile(r"\.[a-z]{2,3}\.md$")


@dataclass(frozen=True)
class Entry:
    """A page of the manual."""

    path: str
    group: str
    """Title of its group. Empty for the first page"""
    category: Category | None = None
    """For a page of a plugin"""
    plugin: DocumentedPlugin | None = None
    parent: str = ""
    """Path of the first page of the plugin, for its other pages"""


@dataclass(frozen=True)
class RenderedPage:
    """A page with its HTML."""

    entry: Entry
    page: Page
    html: str
    source: str
    """Address of the file in the installed version, or empty"""
    edit: str
    """Address to change the present version of the file, or empty"""


@dataclass
class Manual:
    """The manual in one language for one kind of user."""

    documentation: Documentation
    reader: Reader
    language: str
    is_admin: bool
    entries: dict[str, Entry] = field(init=False)
    """The pages by their paths, in the order of the table of contents"""
    _first_pages: dict[str, str] = field(init=False, default_factory=dict)
    """The paths of README files with the pages that are shown instead"""

    def __post_init__(self) -> None:
        self.entries = {START: Entry(START, "")} if self.documentation.file(START) else {}
        plugins = [plugin for plugin in self.documentation.plugins() if self.is_admin or self._is_for_users(plugin)]
        for link in read_links(START, self._text(START)) if self.entries else []:
            if link.path == PLUGINS and self.documentation.file(PLUGINS):
                self._add(Entry(PLUGINS, link.group))
                for category in Category:
                    for plugin in plugins:
                        if plugin.category is category:
                            first, *others = self._pages_of(plugin)
                            self._first_pages[plugin.readme] = first
                            self._add(Entry(first, link.group, category, plugin))
                            for path in others:
                                self._add(Entry(path, link.group, category, plugin, parent=first))
            elif self._is_page(link.path) and self.documentation.file(link.path):
                self._add(Entry(link.path, link.group))

    def page(self, path: str) -> Page:
        """Title, headings and sections of a page in the language of the user."""
        file = self.documentation.file(self._localized(path))
        if file is None:
            raise NotFound(f"The manual has no page '{path}'")
        return self.reader.read(file)

    def render(self, path: str) -> RenderedPage:
        """A page with its HTML."""
        entry = self.entries.get(path)
        if entry is None:
            raise NotFound(f"The manual has no page '{path}'")
        html = render(self._text(path), lambda link: self._target(path, link), lambda source: self._image(path, source))
        file = self._localized(path)
        repository = entry.plugin.repository if entry.plugin else REPOSITORY
        is_own = repository.startswith(REPOSITORY)
        return RenderedPage(
            entry=entry,
            page=self.page(path),
            html=html,
            source=self._at_github(file) if is_own else repository,
            edit=f"{REPOSITORY}/edit/main/{file}" if is_own else "",
        )

    def _add(self, entry: Entry) -> None:
        self.entries.setdefault(entry.path, entry)

    @staticmethod
    def _is_for_users(plugin: DocumentedPlugin) -> bool:
        return plugin.is_running and plugin.category is not Category.DEVELOPMENT

    def _pages_of(self, plugin: DocumentedPlugin) -> list[str]:
        """The pages of a plugin. Its `docs/index.md` comes first, then those that it lists, then all others."""
        pages = [
            path
            for path in plugin.pages
            # `a.de.md` is a translation only if there is `a.md`
            if not (_TRANSLATION.search(path) and _TRANSLATION.sub(".md", path) in plugin.pages)
        ]
        index = f"plugins/{plugin.id}/docs/index.md"
        if index in pages:
            listed = [index, *(link.path for link in read_links(index, self._text(index), needs_group=False))]
            pages = [path for path in dict.fromkeys([*listed, *pages]) if path in pages]
        return pages or [plugin.readme]

    def _is_page(self, path: str) -> bool:
        if not path.endswith(".md"):
            return False
        return path.startswith(FOR_USERS) or (self.is_admin and path.startswith(FOR_ADMINISTRATORS))

    def _localized(self, path: str) -> str:
        translated = f"{path.removesuffix('.md')}.{self.language}.md"
        return translated if self.language and self.documentation.file(translated) else path

    def _text(self, path: str) -> str:
        file = self.documentation.file(self._localized(path))
        return file.read_text(encoding="utf-8") if file else ""

    def _at_github(self, path: str) -> str:
        return f"{REPOSITORY}/blob/{self.documentation.version.commit or 'main'}/{path}"

    def _target(self, page: str, link: str) -> Target | None:
        """What a link on a page leads to."""
        resolved = resolve(page, link)
        if resolved is None:
            is_address = link.startswith(("https://", "http://", "mailto:"))
            return _elsewhere(link) if is_address else None
        path, anchor = resolved
        if path not in self.entries and path in self._first_pages:
            # The README has other headings
            path, anchor = self._first_pages[path], ""
        if path in self.entries:
            return Target(
                "a",
                {
                    "href": f"#manual={quote(path.removeprefix('docs/'))}:{quote(anchor)}",
                    "data-page": path,
                    "data-section": anchor,
                },
            )
        plugin = self.entries[page].plugin
        if path.startswith("plugins/") and path.endswith(f"/{README}"):
            # A plugin that does not run here, or that is not installed
            return Target("span", {"data-missing": ""})
        if plugin and not plugin.repository.startswith(REPOSITORY):
            return None
        return _elsewhere(self._at_github(path) + (f"#{anchor}" if anchor else ""))

    def _image(self, page: str, source: str) -> str | None:
        resolved = resolve(page, source)
        return resolved[0] if resolved and find_image(self.documentation, resolved[0]) else None


def find_image(documentation: Documentation, path: str) -> tuple[str, str] | None:
    """Whether there is an image that belongs to a page of the manual.

    Args:
        documentation: The files
        path: Path in the repository. It can come from a request

    Returns:
        Its place on the disk and its media type, or None
    """
    file = documentation.file(path)
    if file is None or not (path.startswith((FOR_USERS, FOR_ADMINISTRATORS)) or _IMAGE_OF_PLUGIN.match(path)):
        return None
    media_type = IMAGES.get(file.suffix.lower())
    return (str(file), media_type) if media_type else None


def _elsewhere(address: str) -> Target:
    return Target("a", {"href": address, "target": "_blank", "rel": "noopener noreferrer"})
