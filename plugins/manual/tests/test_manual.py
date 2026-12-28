import re
import time
from pathlib import Path
from typing import Any

import pytest
from bibliograph.config import ROOT
from fastapi.testclient import TestClient

from conftest import StartApp
from plugins.manual.server.pages import Link, Target, read_links, read_page, render, resolve
from plugins.manual.server.search import Query, Section, excerpt, search

URL = "/api/v1/plugins/manual"

INDEX = """# Manual

Welcome.

- [Not in a group](searching.md)

## Tasks

- [Searching](searching.md), see also [the web](https://example.org)
- [Missing](missing.md)

## Administration

- [Installing](../administration/installing.md)

## Details

- [Plugins](../../plugins/README.md)
"""

SEARCHING = """# Searching

Enter *words*. See [below](#rules), [a](../../plugins/a/README.md#use), [b](../../plugins/b/README.md),
[installing](../administration/installing.md) and [the source](../../server/x.py).

![A window](images/window.png) ![Gone](images/gone.png) ![Elsewhere](https://example.org/x.png)

## Rules

> [!NOTE]
> All words are required.

## Rules

<script>alert(1)</script> [bad](javascript:alert(1))
"""


def write_plugin(directory: Path, name: str, manifest: str = "", readme: str = "") -> None:
    directory.mkdir(parents=True)
    (directory / "plugin.toml").write_text(
        f'id = "{directory.name}"\nname = "{name}"\nversion = "1.2"\napi = 1\n{manifest}'
    )
    (directory / "README.md").write_text(f"# {name}\n\n{readme}")


@pytest.fixture
def docs(tmp_path: Path) -> Path:
    """Pages, and three plugins `a`, `b` and `c`."""
    docs = tmp_path / "docs"
    (docs / "user-manual" / "images").mkdir(parents=True)
    (docs / "administration").mkdir()
    (docs / "development").mkdir()
    (docs / "user-manual" / "index.md").write_text(INDEX)
    (docs / "user-manual" / "searching.md").write_text(SEARCHING)
    (docs / "user-manual" / "searching.de.md").write_text("# Suchen\n\nWörter eingeben.")
    (docs / "user-manual" / "images" / "window.png").write_bytes(b"png")
    (docs / "user-manual" / "images" / "window.svg").write_text("<svg/>")
    (docs / "administration" / "installing.md").write_text("# Installing\n\nOn a server.")
    (docs / "development" / "secret.md").write_text("# Not in the manual")
    plugins = tmp_path / "plugins"
    write_plugin(plugins / "a", "Alpha", 'category = "services"', "## Use\n\nIt needs [the other](../b/README.md).")
    write_plugin(plugins / "b", "Beta", 'category = "library"\nenabled = false', "Text")
    write_plugin(
        plugins / "c", "Gamma", 'category = "development"\nrequired = true\nrepository = "https://example.org/c"'
    )
    (plugins / "README.md").write_text("# Plugins\n\n[a](a/README.md)")
    return docs


@pytest.fixture
def clients(start_app: StartApp, docs: Path) -> tuple[TestClient, TestClient]:
    """An administrator and a user, with plugin `a` on and `b` off."""
    app = start_app("manual", "a", plugin_dirs=(docs.parent / "plugins", ROOT / "plugins"), docs_dir=docs)
    return app.login("admin"), app.add_user("ann")


def contents(client: TestClient, language: str = "") -> dict[str, dict[str, Any]]:
    pages = client.get(f"{URL}/contents", params={"language": language}).json()["pages"]
    # Those of the real plugins are not interesting here
    names = ("a", "b", "c", "README.md")
    return {
        page["path"]: page for page in pages if page["path"][:8] != "plugins/" or page["path"].split("/")[1] in names
    }


def get_page(client: TestClient, path: str, language: str = "") -> dict[str, Any]:
    response = client.get(f"{URL}/page", params={"path": path, "language": language})
    assert response.status_code == 200, response.text
    page: dict[str, Any] = response.json()
    return page


def test_contents_for_users_and_administrators(clients: tuple[TestClient, TestClient]) -> None:
    admin, ann = clients
    assert [
        (path, page["title"], page["group"], page["category"], page["is_off"]) for path, page in contents(admin).items()
    ] == [
        ("docs/user-manual/index.md", "Manual", "", None, False),
        ("docs/user-manual/searching.md", "Searching", "Tasks", None, False),
        ("docs/administration/installing.md", "Installing", "Administration", None, False),
        ("plugins/README.md", "Plugins", "Details", None, False),
        ("plugins/b/README.md", "Beta", "Details", "library", True),
        ("plugins/a/README.md", "Alpha", "Details", "services", False),
        ("plugins/c/README.md", "Gamma", "Details", "development", False),
    ]
    assert list(contents(ann)) == [
        "docs/user-manual/index.md",
        "docs/user-manual/searching.md",
        "plugins/README.md",
        "plugins/a/README.md",
    ]
    version = ann.get(f"{URL}/contents").json()["version"]
    assert version["number"] and version["commit"] == ""


def test_needs_a_login(start_app: StartApp) -> None:
    client = start_app("manual").client
    for route in ("contents", "page?path=x", "find?text=x", "image?path=x"):
        assert client.get(f"{URL}/{route}").status_code == 401


def test_page(clients: tuple[TestClient, TestClient]) -> None:
    admin, ann = clients
    page = get_page(ann, "docs/user-manual/searching.md")
    assert page["title"] == "Searching"
    assert [heading["anchor"] for heading in page["headings"]] == ["searching", "rules", "rules-1"]
    assert page["plugin"] is None
    assert page["source"].endswith("/blob/main/docs/user-manual/searching.md")
    assert page["edit"].endswith("/edit/main/docs/user-manual/searching.md")
    html = page["html"]
    assert '<h2 data-anchor="rules-1">' in html
    assert (
        '<a href="#manual=user-manual/searching.md:rules" data-page="docs/user-manual/searching.md" data-section="rules">'
        in html
    )
    assert 'data-page="plugins/a/README.md" data-section="use"' in html
    # Switched off, or only for administrators
    assert '<span data-missing="">b</span>' in html
    assert 'href="https://github.com/cboulanger/bibliograph/blob/main/docs/administration/installing.md"' in html
    assert 'data-page="docs/administration/installing.md"' in get_page(admin, page["path"])["html"]
    assert 'href="https://github.com/cboulanger/bibliograph/blob/main/server/x.py" target="_blank"' in html
    # Images are loaded by the client, and only those of the manual
    assert html.count("<img") == 1
    assert '<img data-image="docs/user-manual/images/window.png"' in html
    assert "example.org/x.png" not in html
    assert '<blockquote data-note="note">\n<p>All words' in html
    assert "<script" not in html
    assert 'href="javascript' not in html


def test_readme(clients: tuple[TestClient, TestClient]) -> None:
    admin, ann = clients
    page = get_page(ann, "plugins/a/README.md")
    assert page["plugin"] == {"name": "Alpha", "version": "1.2", "is_running": True}
    # Nobody knows where the plugin comes from
    assert (page["source"], page["edit"]) == ("", "")
    assert get_page(admin, "plugins/c/README.md")["source"] == "https://example.org/c"
    real = get_page(ann, "plugins/manual/README.md")
    assert real["source"].endswith("/blob/main/plugins/manual/README.md")


def test_directory_docs_of_a_plugin_replaces_its_readme(clients: tuple[TestClient, TestClient], docs: Path) -> None:
    _, ann = clients
    directory = docs.parent / "plugins" / "a" / "docs"
    directory.mkdir()
    # Without pages in it, the README stays
    (directory / "picture.png").write_bytes(b"png")
    assert "plugins/a/README.md" in contents(ann)
    (directory / "b.md").write_text("# B")
    (directory / "a.md").write_text("# A\n\nSee [the plugin](../README.md#use), [B](b.md). ![x](picture.png)")
    (directory / "a.de.md").write_text("# Ä")
    names = [path for path in contents(ann) if path.startswith("plugins/a/")]
    assert names == ["plugins/a/docs/a.md", "plugins/a/docs/b.md"]

    # An index decides about the order
    (directory / "index.md").write_text("# Alpha in detail\n\n- [B](b.md)\n- [Beta](../../b/README.md)")
    pages = {path: page for path, page in contents(ann, "de").items() if path.startswith("plugins/a/")}
    assert [(path, page["title"], page["parent"]) for path, page in pages.items()] == [
        ("plugins/a/docs/index.md", "Alpha in detail", ""),
        ("plugins/a/docs/b.md", "B", "plugins/a/docs/index.md"),
        ("plugins/a/docs/a.md", "Ä", "plugins/a/docs/index.md"),
    ]
    assert ann.get(f"{URL}/page", params={"path": "plugins/a/README.md"}).status_code == 404
    # Links to the README lead to the first page
    page = get_page(ann, "plugins/a/docs/a.md")
    assert page["plugin"]["name"] == "Alpha"
    assert 'data-page="plugins/a/docs/index.md" data-section=""' in page["html"]
    assert 'data-page="plugins/a/docs/b.md"' in page["html"]
    assert 'data-image="plugins/a/docs/picture.png"' in page["html"]
    assert 'data-page="plugins/a/docs/index.md"' in get_page(ann, "docs/user-manual/searching.md")["html"]
    assert ann.get(f"{URL}/image", params={"path": "plugins/a/docs/picture.png"}).content == b"png"


def test_pages_that_are_not_there(clients: tuple[TestClient, TestClient]) -> None:
    _, ann = clients
    for path in (
        "docs/user-manual/missing.md",
        "docs/administration/installing.md",
        "docs/development/secret.md",
        "docs/user-manual/../development/secret.md",
        "plugins/b/README.md",
        "plugins/a/plugin.toml",
    ):
        assert ann.get(f"{URL}/page", params={"path": path}).status_code == 404, path


def test_languages(clients: tuple[TestClient, TestClient]) -> None:
    _, ann = clients
    assert contents(ann, "de")["docs/user-manual/searching.md"]["title"] == "Suchen"
    page = get_page(ann, "docs/user-manual/searching.md", "de")
    assert "Wörter" in page["html"]
    assert page["edit"].endswith("searching.de.md")
    # Without a translation, the original
    assert get_page(ann, "plugins/a/README.md", "de")["title"] == "Alpha"
    assert ann.get(f"{URL}/contents", params={"language": "../x"}).status_code == 422
    found = ann.get(f"{URL}/find", params={"text": "worter", "language": "de"}).json()
    assert [section["title"] for section in found["sections"]] == ["Suchen"]


def test_find(clients: tuple[TestClient, TestClient]) -> None:
    _, ann = clients
    found = ann.get(f"{URL}/find", params={"text": "Required"}).json()
    assert found["words"] == ["required"]
    assert found["sections"][0] == {
        "path": "docs/user-manual/searching.md",
        "title": "Searching",
        "group": "Tasks",
        "heading": "Rules",
        "anchor": "rules",
        "excerpt": "All words are required.",
    }
    # What a user cannot open is not found either
    paths = [[hit["path"] for hit in client.get(f"{URL}/find?text=server").json()["sections"]] for client in clients]
    assert "docs/administration/installing.md" in paths[0]
    assert "docs/administration/installing.md" not in paths[1]


def test_images(clients: tuple[TestClient, TestClient]) -> None:
    _, ann = clients
    response = ann.get(f"{URL}/image", params={"path": "docs/user-manual/images/window.png"})
    assert (response.content, response.headers["content-type"]) == (b"png", "image/png")
    for path in (
        "docs/user-manual/images/window.svg",
        "docs/user-manual/index.md",
        "docs/x.png",
        "plugins/a/README.md",
    ):
        assert ann.get(f"{URL}/image", params={"path": path}).status_code == 404


def test_changes_appear_without_a_restart(clients: tuple[TestClient, TestClient], docs: Path) -> None:
    _, ann = clients
    contents(ann)
    page = docs / "user-manual" / "searching.md"
    page.write_text("# Finding")
    assert contents(ann)["docs/user-manual/searching.md"]["title"] == "Finding"


def test_resolves_links() -> None:
    page = "docs/user-manual/a.md"
    at_github = "https://github.com/cboulanger/bibliograph/blob/main/docs/user-manual/b.md#x"
    assert resolve(page, "b.md#x") == resolve(page, at_github) == ("docs/user-manual/b.md", "x")
    assert resolve(page, "#%C3%A4") == (page, "ä")
    assert resolve(page, "./../../plugins/a/README.md") == ("plugins/a/README.md", "")
    for elsewhere in ("https://example.org", "mailto:a@example.org", "/x.md", "../../../x.md"):
        assert resolve(page, elsewhere) is None


def test_reads_headings_and_links() -> None:
    page = read_page("Before\n\n# A `b` & [c](d.md)!\n\n## Übung 1.2_x\n\n```bash\nrun it\n```\n")
    assert [heading.anchor for heading in page.headings] == ["a-b--c", "übung-12_x"]
    assert [(section.heading, section.text) for section in page.sections] == [
        ("", "Before"),
        ("", ""),
        ("Übung 1.2_x", "run it"),
    ]
    links = read_links(
        "docs/a.md", "## A\n\n[no](x.md)\n\n- [yes](y.md)\n  - [below](z.md)\n\n## B\n\n1. [last](a/b.md)"
    )
    assert links == [Link("docs/y.md", "A"), Link("docs/z.md", "A"), Link("docs/a/b.md", "B")]


def test_links_can_be_refused() -> None:
    html = render("[**a**](b) ![c](d.png)", lambda _: None, lambda _: None)
    assert html == "<p><span><strong>a</strong></span> c</p>\n"
    assert (
        render("[a](b)", lambda link: Target("a", {"href": link + '"'}), lambda _: None)
        == '<p><a href="b&quot;">a</a></p>\n'
    )


REVIEW = """# Review workflow

Intro about the review of documents.

## Disputed units

A unit is disputed when votes are tied.

## Rules of thumb

Keep one personal version. A unit stays disputed until the reviewer accepts.
"""
TOKENS = "# Personal access tokens\n\n## Creating a token\n\nOpen the menu.\n\n## Using a token\n\nPut it in a file.\n"
TUTORIAL = "# Tutorial\n\n## Step 1: Start\n\nRésumé of the steps; disputed findings are discussed.\n"
PAGES = [
    (path, read_page(text).sections) for path, text in (("review", REVIEW), ("tokens", TOKENS), ("tutorial", TUTORIAL))
]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # A heading counts more than the text, and the sections of a page stay together
        ("disputed", ["review#disputed-units", "review#rules-of-thumb", "tutorial#step-1-start"]),
        # The title counts most
        ("access token", ["tokens#", "tokens#creating-a-token", "tokens#using-a-token"]),
        # Beginnings of words, and words in the title of the page
        ("tok creat", ["tokens#creating-a-token"]),
        ("personal using", ["tokens#using-a-token"]),
        # Exact words
        ('"votes are tied"', ["review#disputed-units"]),
        ('"tied votes"', []),
        # Without accents, and an open quotation mark
        ("resume", ["tutorial#step-1-start"]),
        ('"resume', ["tutorial#step-1-start"]),
        ("disputed nonsense", []),
        (" - ", []),
    ],
)
def test_search(text: str, expected: list[str]) -> None:
    assert [f"{hit.path}#{hit.section.anchor}" for hit in search(PAGES, Query.parse(text))] == expected


def test_excerpts() -> None:
    text = f"{'word ' * 40}the needle is here {'tail ' * 40}".strip()
    found = excerpt(text, ["needle"], 40)
    assert re.fullmatch(r"… \w.*needle.*\w …", found) and len(found) < 60
    assert excerpt("short", ["x"]) == "short"
    # The heading says it already
    assert search(PAGES, Query.parse("creating"))[0].excerpt == ""


def test_search_is_fast_with_long_texts() -> None:
    section = Section.create("Title", "", "", "ab_" * 100_000 + " " * 100_000)
    start = time.monotonic()
    search([("page", [section])], Query.parse('"' * 100 + "ab " * 30))
    read_page("[" * 2000 + "# " * 2000)
    assert time.monotonic() - start < 5


# The real manual


@pytest.fixture
def real_admin(start_app: StartApp) -> TestClient:
    return start_app("manual").login("admin")


def test_all_pages_can_be_reached(real_admin: TestClient) -> None:
    pages = [page["path"] for page in real_admin.get(f"{URL}/contents").json()["pages"]]
    files = [*ROOT.glob("docs/user-manual/**/*.md"), *ROOT.glob("docs/administration/**/*.md")]
    for readme in ROOT.glob("plugins/*/README.md"):
        files += [*readme.parent.glob("docs/**/*.md")] or [readme]
    originals = [file.relative_to(ROOT).as_posix() for file in files if not re.search(r"\.[a-z]{2}\.md$", file.name)]
    assert sorted(pages) == sorted([*originals, "plugins/README.md"])


def test_links_and_images_of_the_manual(real_admin: TestClient) -> None:
    paths = [page["path"] for page in real_admin.get(f"{URL}/contents").json()["pages"]]
    pages = {path: get_page(real_admin, path) for path in paths}
    mistakes = []
    for path, page in pages.items():
        text = (ROOT / path).read_text(encoding="utf-8")
        assert text.startswith(f"# {page['title']}\n") or "`" in page["title"], path
        for target, anchor in re.findall(r'data-page="([^"]*)" data-section="([^"]*)"', page["html"]):
            if anchor and anchor not in [heading["anchor"] for heading in pages[target]["headings"]]:
                mistakes.append(f"{path}: no heading '{anchor}' in {target}")
        for target in re.findall(r'href="https://github.com/cboulanger/bibliograph/blob/main/([^"#]*)', page["html"]):
            if not (ROOT / target).exists():
                mistakes.append(f"{path}: no file {target}")
        if "data-missing" in page["html"]:
            mistakes.append(f"{path}: link to a plugin that does not exist")
        if text.count("![") != page["html"].count("data-image"):
            mistakes.append(f"{path}: an image is missing")
    assert mistakes == []
