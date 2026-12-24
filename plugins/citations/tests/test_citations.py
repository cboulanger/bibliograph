import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp
from citeproc import model
from fastapi.testclient import TestClient

from conftest import StartApp

PLUGIN = "/api/v1/plugins/citations"
REFERENCES = "/api/v1/plugins/references/libraries"
DIRECTORIES: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")

Json = dict[str, Any]

ARTICLE: Json = {
    "type": "journalArticle",
    "fields": {
        "title": "On wild mice",
        "publicationTitle": "Journal of Things",
        "volume": "7",
        "issue": "2",
        "pages": "95-98",
        "date": "1986-04-02",
        "DOI": "10.1000/x",
    },
    "creators": [
        {"role": "author", "family": "van Beethoven", "given": "Ludwig"},
        {"role": "author", "family": "Knuth", "given": "Donald E."},
    ],
}
CHAPTER: Json = {
    "type": "bookSection",
    "fields": {"title": "Ein Kapitel", "bookTitle": "Das Buch", "publisher": "Verlag", "date": "2010", "pages": "1-10"},
    "creators": [
        {"role": "author", "family": "Smith", "given": "Jane"},
        {"role": "editor", "family": "Doe", "given": "John"},
    ],
}


def book(title: str, date: str = "2001", author: str = "World Bank") -> Json:
    creators = [{"role": "author", "family": author}] if author else []
    return {"type": "book", "fields": {"title": title, "date": date}, "creators": creators}


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    app = start_app("simulated_remote", plugin_dirs=DIRECTORIES)
    project = app.core.access.add_project("books")
    for library in ("local", "remote"):
        app.core.libraries.add(library, library, library)
        app.core.access.set_library(project.id, library)
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    user = app.core.access.add_user("ann", "correct horse")
    app.core.access.set_member(app.core.access.find_project("books").id, user.id, Right.EDIT)
    return app.login("ann")


def cite(
    client: TestClient, items: list[Json], style: str = "apa", language: str = "en", library: str = "local"
) -> Any:
    """Store the items and format them."""
    results = client.post(f"{REFERENCES}/{library}/items", json=items).json()
    assert [result["status"] for result in results] == ["saved"] * len(items)
    request = {"style": style, "items": [result["key"] for result in results], "language": language}
    response = client.post(f"{PLUGIN}/libraries/{library}/citations", json=request)
    assert response.status_code == 200, response.text
    return response.json()


def texts(entries: list[Json]) -> list[str]:
    return [entry["text"] for entry in entries]


@pytest.mark.parametrize("library", ["local", "remote"])
def test_all_kinds_of_libraries(ann: TestClient, library: str) -> None:
    [entry] = cite(ann, [book("A Book", author="Doe")], library=library)
    assert (entry["text"], entry["citation_text"]) == ("Doe. (2001). A Book.", "(Doe, 2001)")


def test_bibliography_and_references(ann: TestClient) -> None:
    chapter, article = cite(ann, [ARTICLE, CHAPTER])
    assert article["html"] == (
        "van Beethoven, L., &amp; Knuth, D. E. (1986). On wild mice. <i>Journal of Things</i>, <i>7</i>(2), 95–98. https://doi.org/10.1000/x"
    )
    assert article["citation_text"] == "(van Beethoven & Knuth, 1986)"
    assert chapter["text"] == "Smith, J. (2010). Ein Kapitel. In J. Doe (ed.), Das Buch (pp. 1–10). Verlag."


@pytest.mark.parametrize(
    ("style", "language", "expected"),
    [
        (
            "chicago-notes-bibliography",
            "en",
            "van Beethoven, Ludwig, and Donald E. Knuth. “On wild mice.” Journal of Things 7, no. 2 (1986): 95–98. https://doi.org/10.1000/x.",
        ),
        (
            "chicago-notes-bibliography",
            "de",
            "van Beethoven, Ludwig, und Donald E. Knuth. „On wild mice“. Journal of Things 7, Nr. 2 (1986): 95–98. https://doi.org/10.1000/x.",
        ),
        (
            "ieee",
            "en",
            "[1] L. van Beethoven and D. E. Knuth, “On wild mice,” Journal of Things, vol. 7, no. 2, pp. 95–98, Apr. 1986, doi: 10.1000/x.",
        ),
    ],
)
def test_styles_and_languages(ann: TestClient, style: str, language: str, expected: str) -> None:
    [text] = texts(cite(ann, [ARTICLE], style, language))
    assert text.casefold() == expected.casefold()


def test_capital_letters_only_in_english_titles(ann: TestClient) -> None:
    journal = {**ARTICLE, "fields": {**ARTICLE["fields"], "publicationTitle": "Annalen der Physik"}}
    german = {**journal, "fields": {**journal["fields"], "language": "de"}}
    assert "Annalen der Physik" in texts(cite(ann, [journal], language="de"))[0]
    assert "Annalen der Physik" in texts(cite(ann, [german]))[0]
    assert "Annalen Der Physik" in texts(cite(ann, [journal]))[0]


def test_every_style_works(ann: TestClient) -> None:
    styles = ann.get(f"{PLUGIN}/styles").json()
    assert len(styles) >= 14
    assert [style["title"].casefold() for style in styles] == sorted(style["title"].casefold() for style in styles)
    for style in styles:
        entries = cite(ann, [ARTICLE, book("Undated", "n.d.", "")], style["id"])
        assert any("Knuth" in text or "KNUTH" in text for text in texts(entries)), style
        assert any("Undated" in text for text in texts(entries)), style


def test_same_name_and_year(ann: TestClient) -> None:
    entries = cite(ann, [book("Second"), book("First")])
    assert [entry["citation_text"] for entry in entries] == ["(World Bank, 2001a)", "(World Bank, 2001b)"]
    assert texts(entries)[0] == "World Bank. (2001a). First."


def test_title_instead_of_missing_names_appears_once(ann: TestClient) -> None:
    for style in ("apa", "chicago-author-date", "modern-language-association"):
        [text] = texts(cite(ann, [book("Nobody wrote this", author="")], style))
        assert text.casefold().count("nobody wrote this") == 1


def test_everything_from_items_is_escaped(ann: TestClient) -> None:
    attack = '<script>alert(1)</script> <img src=x onerror="a()"> &lt;b&gt; \ue001i\ue002'
    item = {
        "type": "webpage",
        "fields": {
            "title": f"The <i>Mus</i> {attack}",
            "websiteTitle": attack,
            "url": "https://example.org/<script>?a=1&b=2",
            "date": "2001",
        },
        "creators": [{"role": "author", "family": f"Evil {attack}", "given": attack}],
    }
    for style in ann.get(f"{PLUGIN}/styles").json():
        [entry] = cite(ann, [item], style["id"])
        for part in ("html", "citation_html"):
            lowered = entry[part].lower()
            assert "<script" not in lowered and "<img" not in lowered, style
            assert not any(0xE000 <= ord(character) < 0xF900 for character in lowered)
    [entry] = cite(ann, [item])
    assert "<i>Mus</i>" in entry["html"] or "<i>mus</i>" in entry["html"]
    assert "a=1&b=2" in entry["text"] and "<script>" in entry["text"]


def test_notes_are_left_out(ann: TestClient) -> None:
    [parent] = ann.post(f"{REFERENCES}/local/items", json=[ARTICLE]).json()
    note = {"type": "note", "fields": {"note": "Read this"}, "parent": parent["key"]}
    [stored] = ann.post(f"{REFERENCES}/local/items", json=[note]).json()
    assert stored["status"] == "saved", stored
    request = {"style": "apa", "items": [stored["key"], parent["key"], "missing", parent["key"]]}
    response = ann.post(f"{PLUGIN}/libraries/local/citations", json=request)
    assert [entry["key"] for entry in response.json()] == [parent["key"]]


def test_refused_requests(app: RunningApp, ann: TestClient) -> None:
    address = f"{PLUGIN}/libraries/local/citations"
    assert ann.post(address, json={"style": "../apa", "items": []}).status_code == 400
    assert ann.post(address, json={"style": "apa", "items": ["x"] * 101}).status_code == 422
    assert ann.post(address, json={"style": "apa", "items": []}).json() == []
    app.core.access.add_user("bob", "correct horse")
    refused = app.login("bob").post(address, json={"style": "apa", "items": []}).status_code
    assert refused in (403, 404)


def test_styles_of_the_installation(app: RunningApp, ann: TestClient) -> None:
    directory = app.core.settings.data_dir / "plugins" / "citations" / "styles"
    own = (ROOT / "plugins/citations/server/styles/apa.csl").read_text("utf-8")
    (directory / "ours.csl").write_text(own.replace("APA Style 7th edition", "Our style"), "utf-8")
    (directory / "broken.csl").write_text("<style", "utf-8")
    admin = app.login("admin")
    for enabled in (False, True):
        assert admin.put("/api/v1/plugins/citations", json={"enabled": enabled}).status_code == 204
    styles = {style["id"]: style["title"] for style in ann.get(f"{PLUGIN}/styles").json()}
    assert styles["ours"] == "Our style"
    assert "broken" not in styles


def test_switching_on_again_and_again(app: RunningApp, ann: TestClient) -> None:
    admin = app.login("admin")
    before = texts(cite(ann, [ARTICLE, CHAPTER], "chicago-author-date"))
    for enabled in (False, True) * 5:
        assert admin.put("/api/v1/plugins/citations", json={"enabled": enabled}).status_code == 204
    assert texts(cite(ann, [ARTICLE, CHAPTER], "chicago-author-date")) == before
    originals = vars(model)["bibliograph_originals"]
    assert all(function.__module__.startswith("citeproc") for function in originals.values())


def test_large_selections_and_several_users(ann: TestClient) -> None:
    items = [book(f"Title {number}", str(1990 + number % 50), f"Name {number % 30}") for number in range(100)]
    results = ann.post(f"{REFERENCES}/local/items", json=items).json()
    request = {"style": "chicago-author-date", "items": [result["key"] for result in results]}

    def ask(language: str) -> list[Json]:
        response = ann.post(f"{PLUGIN}/libraries/local/citations", json={**request, "language": language})
        found: list[Json] = response.json()
        return found

    start = time.monotonic()
    with ThreadPoolExecutor() as pool:
        answers = list(pool.map(ask, ["en", "de"] * 2))
    assert time.monotonic() - start < 60
    assert [len(answer) for answer in answers] == [100] * 4
    assert answers[0] == answers[2] and answers[1] == answers[3]
