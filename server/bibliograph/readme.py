"""Shows the README of a plugin as a page."""

from html import escape

from markdown_it import MarkdownIt

CONTENT_SECURITY_POLICY = "default-src 'none'; style-src 'unsafe-inline'"
"""The page needs only its own styles. Nothing in the file can run a script or load something"""

_STYLE = """
:root { color-scheme: light dark; }
body { max-width: 46rem; margin: 2rem auto; padding: 0 1rem; font: 1rem/1.55 system-ui, sans-serif; }
h1, h2, h3 { line-height: 1.25; }
h2 { margin-top: 2rem; }
code { font-size: 0.9em; }
pre { overflow-x: auto; padding: 0.75rem; border: 1px solid #8886; border-radius: 0.375rem; }
table { border-collapse: collapse; }
th, td { padding: 0.3rem 0.6rem; border: 1px solid #8886; text-align: left; vertical-align: top; }
"""

# HTML in the file is shown as text, and links that would run a script stay text
_MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable("table")


def readme_page(title: str, markdown: str) -> str:
    """Turn a README into a complete HTML page.

    Args:
        title: Title of the page, as plain text
        markdown: Content of the file
    """
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<style>{_STYLE}</style>
</head>
<body>
{_MARKDOWN.render(markdown)}</body>
</html>
"""
