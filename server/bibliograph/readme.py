"""Turns the README of a plugin into HTML."""

from markdown_it import MarkdownIt

# HTML in the file is shown as text, and links that would run a script stay text. Images would be loaded from elsewhere
_MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable("table").disable("image")


def readme_html(markdown: str) -> str:
    """Turn a README into HTML that can be shown inside the application.

    Args:
        markdown: Content of the file
    """
    return str(_MARKDOWN.render(markdown))
