from pathlib import Path

import pytest
from bibliograph.access import Right
from bibliograph.config import ROOT
from bibliograph.testing import RunningApp, recorded_answers
from fastapi.testclient import TestClient

from conftest import StartApp

PLUGIN = "/api/v1/plugins/sources"
REFERENCES = "/api/v1/plugins/references/libraries"


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    directories: tuple[Path, ...] = (ROOT / "plugins", ROOT / "tests" / "plugins")
    app = start_app("simulated_remote", plugin_dirs=directories)
    project = app.core.access.add_project("books")
    for library in ("local", "remote"):
        app.core.libraries.add(library, library, library)
        app.core.access.set_library(project.id, library)
    app.core.web.answer_with(recorded_answers(directories))
    return app


def member(app: RunningApp, name: str, right: Right) -> TestClient:
    user = app.core.access.add_user(name, "correct horse")
    app.core.access.set_member(app.core.access.find_project("books").id, user.id, right)
    return app.login(name)


@pytest.mark.parametrize("library", ["local", "remote"])
def test_find_and_import(app: RunningApp, library: str) -> None:
    ann = member(app, "ann", Right.EDIT)
    assert "Crossref" in [source["label"] for source in ann.get(f"{PLUGIN}/sources").json()]
    found = ann.get(f"{PLUGIN}/sources/crossref/items", params={"text": "x"}).json()["items"]
    response = ann.post(f"{PLUGIN}/libraries/{library}/items", json={"items": [each["item"] for each in found]})
    result = response.json()
    item = ann.get(f"{REFERENCES}/{library}/items/{result['keys'][0]}").json()
    assert item["fields"]["publicationTitle"] == "Journal of Findings"
    assert item["creators"][0]["pids"] == ["https://orcid.org/0000-0002-1825-0097"]
    if library == "remote":
        # It has no chapters
        assert result["problems"] == ["The second finding: this library has no items of the type 'bookSection'"]
    else:
        chapter = ann.get(f"{REFERENCES}/{library}/items/{result['keys'][1]}").json()
        assert chapter["fields"]["bookTitle"] == "Book of Findings"


def test_what_the_type_has_no_field_for_is_kept(app: RunningApp) -> None:
    ann = member(app, "ann", Right.EDIT)
    fields = {"title": "T", "eventPlace": "Bonn", "extra": "Known", "volume": ""}
    item = {"type": "book", "fields": fields, "creators": [{"role": "inventor", "family": "X"}]}
    [key] = ann.post(f"{PLUGIN}/libraries/local/items", json={"items": [item]}).json()["keys"]
    stored = ann.get(f"{REFERENCES}/local/items/{key}").json()
    assert stored["fields"] == {"title": "T", "extra": "Known\neventPlace: Bonn"}
    assert stored["creators"][0]["role"] == "author"


def test_mistakes_and_rights(app: RunningApp) -> None:
    bob = member(app, "bob", Right.VIEW)
    item = {"type": "book", "fields": {"title": "T"}}
    assert bob.post(f"{PLUGIN}/libraries/local/items", json={"items": [item]}).status_code == 403
    items = f"{PLUGIN}/sources/crossref/items"
    assert bob.get(items, params={"text": " "}).status_code == 400
    assert bob.get(items, params={"text": "x", "limit": 1000}).status_code == 400
    assert bob.get(f"{PLUGIN}/sources/unknown/items", params={"text": "x"}).status_code == 400
    assert app.client.get(items, params={"text": "x"}).status_code == 401
