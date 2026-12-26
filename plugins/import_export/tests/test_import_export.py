import random
import time
from pathlib import Path
from typing import Any

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

REFERENCES = "/api/v1/plugins/references/libraries"
FILES = "/api/v1/plugins/import_export/libraries"
BIBTEX = (Path(__file__).parent / "library.bib").read_text(encoding="utf-8")

Json = dict[str, Any]


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", plugin_dirs=directories)
    project = app.core.access.add_project("books")
    for library, kind in (("local", "local"), ("second", "local"), ("remote", "remote")):
        app.core.libraries.add(library, library, kind)
        app.core.access.set_library(project.id, library)
    return app


@pytest.fixture
def ann(app: RunningApp) -> TestClient:
    user = app.core.access.add_user("ann", "correct horse")
    app.core.access.set_member(app.core.access.find_project("books").id, user.id, Right.EDIT)
    return app.login("ann")


def load(app: RunningApp, client: TestClient, library: str, text: str, name: str = "", **more: Any) -> Json:
    response = client.post(f"{FILES}/{library}/imports", json={"name": name, "text": text, **more})
    assert response.status_code == 200, response.text
    for _ in range(500):
        job = app.core.jobs.manager.store.get(response.json()["job"])
        assert job is not None
        if job.finished:
            assert isinstance(job.result, dict), job.error
            return job.result
        time.sleep(0.02)
    raise TimeoutError


def export(client: TestClient, library: str, format_id: str, **more: Any) -> str:
    response = client.post(f"{FILES}/{library}/exports", json={"format": format_id, **more})
    assert response.status_code == 200, response.text
    text: str = response.json()["text"]
    return text


def items(client: TestClient, library: str) -> dict[str, Json]:
    """All items by their titles."""
    rows = client.get(f"{REFERENCES}/{library}/items", params={"limit": 1000}).json()["items"]
    found = [client.get(f"{REFERENCES}/{library}/items/{row['key']}").json() for row in rows]
    return {item["fields"].get("title", ""): item for item in found}


def names(item: Json) -> list[tuple[str, str, str | None]]:
    return [(creator["role"], creator["family"], creator["given"]) for creator in item["creators"]]


def add(client: TestClient, library: str, *changes: Json) -> None:
    results = client.post(f"{REFERENCES}/{library}/items", json=list(changes)).json()
    assert [result["status"] for result in results] == ["saved"] * len(changes), results


def test_read_bibtex(app: RunningApp, ann: TestClient) -> None:
    result = load(app, ann, "local", BIBTEX, "library.bib", new_folder="New")
    assert result["imported"] == 4
    [problem] = result["problems"]
    assert problem.startswith("Line 28: ")
    [folder] = ann.get("/api/v1/plugins/folders/libraries/local/folders").json()
    assert (folder["name"], folder["key"]) == ("New", result["folder"])
    found = items(ann, "local")

    article = found["The TeXbook: DNA and $\\pi^2$"]
    assert article["folders"] == [folder["key"]]
    assert names(article) == [
        ("author", "Knuth", "Donald E."),
        ("author", "van Beethoven", "Ludwig"),
        ("author", "World Bank", None),
        ("author", "others", None),
    ]
    assert article["tags"] == ["fonts", "computer typesetting"]
    assert article["fields"] == {
        "title": "The TeXbook: DNA and $\\pi^2$",
        "publicationTitle": "TUGboat",
        "volume": "7",
        "issue": "1",
        "pages": "95-98",
        "date": "1986-04",
        "DOI": "10.1000/a_b",
        "citationKey": "knuth:1986",
        "extra": "Reprinted 100% as is\ntex.acknowledgement: Thanks to TUGboat",
    }

    chapter = found["Ein Märchen"]
    assert chapter["type"] == "bookSection"
    assert names(chapter)[:4] == [
        ("author", "von Goethe", "Johann Wolfgang"),
        ("author", "Martin Luther King", "Jr."),
        ("author", "King", "Martin Luther, Jr."),
        ("author", "Šafařík", "P. J."),
    ]
    assert chapter["fields"]["bookTitle"] == "Der große “Band”"
    assert chapter["fields"]["publisher"] == "Müller & Söhne"
    book = found["Der große “Band”"]
    assert names(book) == [
        ("editor", "Galois", "Évariste"),
        ("editor", "Barnes", "Smith and Sons, Inc."),
        ("editor", "de la Vallée Poussin", "C."),
    ]
    assert (book["fields"]["place"], book["fields"]["date"]) == ("København", "1808/1810")
    thesis = found["On things"]["fields"]
    assert (thesis["university"], thesis["date"]) == ("Universität Zürich", "ca. 1920")


def test_import_edit_and_export_keeps_all_names(app: RunningApp, ann: TestClient) -> None:
    """What phase 4 of the specification asks for."""
    load(app, ann, "local", BIBTEX, "library.bib")
    before = items(ann, "local")
    book = before.pop("On things")
    change = {"key": book["key"], "version": book["version"], "fields": {"title": "On all things", "place": "Zürich"}}
    add(ann, "local", change)
    before["On all things"] = {**book, "fields": {**book["fields"], **change["fields"]}}

    text = export(ann, "local", "bibtex")
    assert "@mastersthesis{thesis," in text
    assert "acknowledgement = {Thanks to TUGboat}" in text
    assert load(app, ann, "second", text, "again.bib")["problems"] == []
    after = items(ann, "second")
    assert after.keys() == before.keys()
    for title, item in before.items():
        for part in ("type", "fields", "tags"):
            assert after[title][part] == item[part], title
        assert names(after[title]) == names(item)


NAMES: list[tuple[str, str | None]] = [
    ("Smith", "J."),
    ("von der Leyen", "Ursula"),
    ("World Bank", None),
    ("Plato", None),
    ("others", None),
    ("Barnes and Noble, Inc.", None),
    ("Smith, Sons", "John and Jane"),
    ("King", "Martin Luther, Jr."),
    ("King", "Martin, Luther, Jr."),
    ("AND", None),
    ("de", "And"),
    ("O'Reilly--Meyer", "T''im"),
    ("{Br}aces\\", "50% & #1_$ ~^`"),
    ("Μαρία", "王 小波"),
    ("X\u00a0Y", "Z"),
    ("\\alpha", "\\beta x"),
    ("Doe,", ", J"),
    ("%", "“Quoted”"),
]


@pytest.mark.parametrize("library", ["local", "remote"])
def test_unusual_names_survive_bibtex(app: RunningApp, ann: TestClient, library: str) -> None:
    letters = ["a", "B", "é", " ", " and ", ",", ", ", "{", "}", "\\", "'", "-", "$", '"', "~", ".", "@", "\\'", "ß"]
    chance = random.Random(4)
    made = ["".join(chance.choices(letters, k=6)).strip() for _ in range(400)]
    known = [*NAMES, *((name, other or None) for name, other in zip(made[::2], made[1::2], strict=True) if name)]
    # White space is reduced
    known = [(" ".join(family.split(" ")), given) for family, given in known]
    known = [
        (" ".join(filter(None, family.split(" "))), " ".join(filter(None, given.split(" "))) if given else None)
        for family, given in known
    ]
    creators = [{"role": "author", "family": family, "given": given} for family, given in known]
    publishers = [family for family, _ in known]
    add(ann, library, {"type": "book", "fields": {"title": "Persons"}, "creators": creators})
    for start in range(0, len(publishers), 100):
        books = [
            {"type": "book", "fields": {"title": f"{start}-{number}", "publisher": publisher}}
            for number, publisher in enumerate(publishers[start : start + 100])
        ]
        add(ann, library, *books)
    before = items(ann, library)
    result = load(app, ann, "second", export(ann, library, "bibtex"), "x.bib")
    assert result["problems"] == []
    after = items(ann, "second")
    assert names(after["Persons"]) == names(before["Persons"])
    for title, item in before.items():
        assert after[title]["fields"].get("publisher") == item["fields"].get("publisher"), title


@pytest.mark.parametrize("format_id", ["bibtex", "ris", "csv"])
def test_round_trip_in_all_formats(app: RunningApp, ann: TestClient, format_id: str) -> None:
    article = {
        "type": "journalArticle",
        "fields": {
            "title": "=1+1: an Article",
            "publicationTitle": "Journal of Müller",
            "volume": "7",
            "issue": "1",
            "pages": "95-98",
            "date": "1986-04-01",
            "ISSN": "1234-5678",
            "abstractNote": "Two, three; and four",
            "citationKey": "key",
            "url": "https://example.org/~a?b=c&d=%20#e_f",
        },
        "creators": [
            {"role": "author", "family": "Knuth", "given": "Donald E."},
            {"role": "author", "family": "World Bank"},
            {"role": "editor", "family": "von Goethe", "given": "J. W."},
        ],
        "tags": ["fonts", "computer typesetting"],
    }
    thesis = {"type": "thesis", "fields": {"title": "Thesis", "university": "Bonn", "date": "2001"}}
    add(ann, "local", article, thesis)
    text = export(ann, "local", format_id)
    assert load(app, ann, "second", text, "unknown.txt")["problems"] == []
    before, after = items(ann, "local"), items(ann, "second")
    for title, item in before.items():
        # RIS and CSV have no citation key of their own
        after[title]["fields"].setdefault("citationKey", item["fields"].get("citationKey"))
        expected = {"citationKey": after[title]["fields"]["citationKey"], **item["fields"]}
        assert after[title]["fields"] == expected
        assert (after[title]["type"], names(after[title])) == (item["type"], names(item))
        assert after[title]["tags"] == item["tags"]


@pytest.mark.parametrize("library", ["local", "remote"])
def test_notes_in_files(app: RunningApp, ann: TestClient, library: str) -> None:
    add(
        ann,
        library,
        {"key": "BOOK", "type": "book", "fields": {"title": "With notes"}},
        {"type": "note", "parent": "BOOK", "fields": {"note": "<p>First &amp; <b>best</b></p><p>= 50 %</p>"}},
        {"type": "note", "parent": "BOOK", "fields": {"note": "Second"}},
        {"key": "OTHER", "type": "book", "fields": {"title": "Without"}},
    )
    ris = export(ann, library, "ris")
    assert ris.count("N1  - ") == 2 and "N1  - First & best = 50 %\r\n" in ris
    for format_id in ("bibtex", "csv"):
        result = load(app, ann, "second", export(ann, library, format_id), format=format_id)
        assert (result["imported"], result["problems"]) == (2, [])
        by_title = items(ann, "second")
        assert by_title.keys() == {"With notes", "Without"}
        book = by_title["With notes"]
        [note] = ann.get(f"{REFERENCES}/second/items/{book['key']}/children").json()
        for part in ("First &amp; best", "= 50 %", "Second"):
            assert part in note["fields"]["note"]
        versions = {item["key"]: item["version"] for item in by_title.values()}
        ann.post(f"{REFERENCES}/second/deleted-items", json=versions)


def test_export_of_a_part(ann: TestClient) -> None:
    add(ann, "local", *({"key": key, "type": "book", "fields": {"title": key}} for key in "ABC"))
    assert export(ann, "local", "ris", items=["C", "A"]).count("TY  - BOOK") == 2
    assert export(ann, "local", "ris", query={"search": "title:b"}).count("TY  - BOOK") == 1
    keys = [line for line in export(ann, "local", "bibtex").splitlines() if line.startswith("@")]
    assert len(set(keys)) == 3
    assert ann.post(f"{FILES}/local/exports", json={"format": "pdf"}).status_code == 400


def test_library_without_a_field_for_the_rest(app: RunningApp, ann: TestClient) -> None:
    text = "@misc{a, author = {Smith, Jane}, title = {Thing}, howpublished = {Web}}\n@book{b, title = {refuse this}}"
    result = load(app, ann, "remote", text, "a.bib")
    assert result["imported"] == 1
    assert result["problems"] == ["a: the library has no fields for howpublished", "refuse this: Not this title"]
    assert names(items(ann, "remote")["Thing"]) == [("author", "Smith", "Jane")]


def test_files_that_cannot_be_read(app: RunningApp, ann: TestClient) -> None:
    for name, text in (("a.bib", "nothing"), ("a.txt", "nothing"), ("a.csv", "x,y\n1,2"), ("a.csv", "")):
        assert ann.post(f"{FILES}/local/imports", json={"name": name, "text": text}).status_code == 400, name
    bob = app.core.access.add_user("bob", "correct horse")
    app.core.access.set_member(app.core.access.find_project("books").id, bob.id, Right.VIEW)
    viewer = app.login("bob")
    assert viewer.post(f"{FILES}/local/imports", json={"name": "a.bib", "text": BIBTEX}).status_code == 403
    assert viewer.post(f"{FILES}/local/exports", json={"format": "ris"}).status_code == 200


def test_formats(ann: TestClient) -> None:
    formats = ann.get("/api/v1/plugins/import_export/formats").json()
    assert [each["id"] for each in formats if each["can_read"]] == ["bibtex", "ris", "csv"]


def test_mistakes_take_no_long_time(ann: TestClient) -> None:
    start = time.monotonic()
    for piece in ("@a{", "@a{b, c = {", '@a{b, c = "', "{", "\n@", "@a", "\\", "$", "@a{b,c=d#", " \t", "@string{a=b"):
        ann.post(f"{FILES}/local/imports", json={"name": "a.bib", "text": piece * (300_000 // len(piece))})
    assert time.monotonic() - start < 20
