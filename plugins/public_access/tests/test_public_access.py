"""Reading without an account."""

import tomllib
from pathlib import Path

import pytest
from bibliograph.access import Right
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient

from conftest import StartApp

ROOT = Path(__file__).parents[3]
PLUGINS = "/api/v1/plugins"
REFERENCES = f"{PLUGINS}/references/libraries"
SETTINGS = f"{PLUGINS}/access_admin/library-settings"
OTHERS = ("citation_links", "graph", "manual", "note_viewer", "pdf_viewer", "relations")
"""Plugins for visitors that are off until somebody ticks them"""

ROUTES = {
    "get /api/v1/active-plugins",
    "get /api/v1/extensions/{plugin}/{path}",
    "get /api/v1/plugins/citation_links/libraries/{library}/items/{key}/cited-by",
    "get /api/v1/plugins/citation_links/libraries/{library}/items/{key}/citing",
    "get /api/v1/plugins/citation_links/libraries/{library}/items/{key}/numbers",
    "get /api/v1/plugins/citations/styles",
    "post /api/v1/plugins/citations/libraries/{library}/citations",
    "get /api/v1/plugins/folders/libraries/{library}/counts",
    "get /api/v1/plugins/folders/libraries/{library}/folders",
    "get /api/v1/plugins/graph/libraries/{library}/items/{key}",
    "get /api/v1/plugins/import_export/formats",
    "post /api/v1/plugins/import_export/libraries/{library}/exports",
    "get /api/v1/plugins/manual/contents",
    "get /api/v1/plugins/manual/find",
    "get /api/v1/plugins/manual/image",
    "get /api/v1/plugins/manual/page",
    "get /api/v1/plugins/preferences/values",
    "get /api/v1/plugins/references/libraries/{library}",
    "get /api/v1/plugins/references/libraries/{library}/items",
    "get /api/v1/plugins/references/libraries/{library}/items/{key}",
    "get /api/v1/plugins/references/libraries/{library}/items/{key}/children",
    "get /api/v1/plugins/references/libraries/{library}/items/{key}/file",
    "get /api/v1/plugins/relations/libraries/{library}/items/{key}/links",
    "get /api/v1/plugins/relations/vocabularies",
    "get /api/v1/plugins/search/items",
    "get /api/v1/plugins/search/libraries/{library}/check-search",
    "get /api/v1/plugins/url_state/parts",
}
"""Everything that visitors can call. Before you add a route, make sure that it changes and stores nothing, sends nothing
to other systems, and reads libraries only through `LibraryStore`"""
WITHOUT_ACCESS = {
    "get /zotero/callback",
    "get /orcid/callback",
    "get /api/v1/health",
    "get /api/v1/id/{library_id}/{key}",
    "get /id/{library_id}/{key}",
    "get /api/v1/session",
    "post /api/v1/session",
    "delete /api/v1/session",
    "post /api/v1/session/guest",
    "post /api/v1/session/account",
    "post /api/v1/session/external/{provider}",
    "delete /api/v1/session/external",
    "get /word/{name}",
}


def tick(app: RunningApp, *plugins: str) -> None:
    root = app.login("admin")
    values = {"plugins": {"own": [], "enabled": dict.fromkeys(plugins, True), "order": []}}
    response = root.put(f"{PLUGINS}/access_admin/plugin-settings/public_access", json=values)
    assert response.status_code == 204, response.text


def change(client: TestClient, library: str, **values: bool) -> int:
    return client.put(f"{SETTINGS}/{library}/public_access", json=values).status_code


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    """The library `books` has what must not become public by accident. `secret` stays closed."""
    app = start_app("public_access")
    ann = app.add_user("ann", "books", Right.MANAGE)
    app.add_member("secret", app.core.access.find_user("ann"), Right.MANAGE)
    ann.post(f"{PLUGINS}/folders/libraries/books/folders", json=[{"key": "FOLDER", "name": "Folder"}])
    items = [
        {"key": "BOOK", "type": "book", "fields": {"title": "Shown book"}, "folders": ["FOLDER"]},
        {"key": "NOTE", "type": "note", "parent": "BOOK", "fields": {"note": "<p>private words</p>"}},
        {"key": "ALONE", "type": "note", "fields": {"note": "<p>private alone</p>"}, "folders": ["FOLDER"]},
        {"key": "OLD", "type": "book", "fields": {"title": "Shown never"}, "folders": ["FOLDER"]},
        {"key": "OLDNOTE", "type": "note", "parent": "OLD", "fields": {"note": "<p>private old</p>"}},
    ]
    saved = ann.post(f"{REFERENCES}/books/items", json=items).json()
    assert [each["status"] for each in saved] == ["saved"] * len(items), saved
    [old] = [each["current"]["version"] for each in saved if each["key"] == "OLD"]
    ann.post(f"{REFERENCES}/books/items", json=[{"key": "OLD", "version": old, "trashed": True}])
    ann.post(f"{REFERENCES}/secret/items", json=[{"key": "S", "type": "book", "fields": {"title": "Shown secret"}}])
    return app


@pytest.fixture
def file(app: RunningApp) -> str:
    """Key of an attachment with a file."""
    response = app.login("ann").post(f"{REFERENCES}/books/items/BOOK/files", params={"name": "a.txt"}, content=b"file")
    key: str = response.json()["key"]
    return key


def test_nothing_is_public_at_first(app: RunningApp) -> None:
    assert app.client.get("/api/v1/session").json()["public"] is None
    assert app.client.get("/api/v1/active-plugins").status_code == 401
    assert app.client.get(f"{REFERENCES}/books/items").status_code == 401


def test_session_of_a_visitor(app: RunningApp) -> None:
    assert change(app.login("ann"), "books", open=True) == 204
    response = app.client.get("/api/v1/session")
    assert "set-cookie" not in response.headers
    session = response.json()
    assert session["user"] is None
    assert session["libraries"] == []
    assert session["public"]["libraries"] == [
        {"id": "books", "name": "books", "right": "visit", "owner": None, "is_shared": False}
    ]
    names = {plugin["id"] for plugin in app.client.get("/api/v1/active-plugins").json()}
    assert names == set(session["public"]["plugins"])
    assert names == {"references", "folders", "preferences", "search", "citations", "import_export", "url_state"}


def test_members_see_other_public_libraries(app: RunningApp) -> None:
    change(app.login("ann"), "books", open=True)
    assert app.login("ann").get("/api/v1/session").json()["public"]["libraries"] == []
    eve = app.add_user("eve")
    session = eve.get("/api/v1/session").json()
    assert session["libraries"] == []
    assert [each["id"] for each in session["public"]["libraries"]] == ["books"]
    assert eve.get(f"{REFERENCES}/books/items").json()["total"] == 1
    assert eve.get(f"{REFERENCES}/books/items/NOTE").status_code == 404
    assert eve.get(f"{REFERENCES}/books/info").status_code == 403
    assert eve.post(f"{REFERENCES}/books/items", json=[]).status_code == 403
    assert eve.get(f"{REFERENCES}/secret/items").status_code == 404
    # Searching everywhere means the own libraries
    assert eve.get(f"{PLUGINS}/search/items", params={"search": "shown"}).json()["libraries"] == []
    # Members of a public library still see everything
    assert app.login("ann").get(f"{REFERENCES}/books/items/NOTE").status_code == 200


def test_only_managers_and_administrators_open_a_library(app: RunningApp) -> None:
    editor = app.add_user("eve", "books", Right.EDIT)
    assert editor.get(SETTINGS).json() == []
    assert change(editor, "books", open=True) == 403
    assert change(app.add_user("bob"), "books", open=True) == 404
    ann = app.login("ann")
    assert {(each["library"], each["plugin"]) for each in ann.get(SETTINGS).json()} == {
        ("books", "public_access"),
        ("secret", "public_access"),
    }
    # Other settings are still for administrators only
    assert ann.put(f"{SETTINGS}/books/references", json={}).status_code == 403
    assert change(ann, "books", open=True) == 204
    # The library belongs to others if it is read-only in the project
    project = app.core.access.find_project("books")
    app.core.access.set_library(project.id, "books", read_only=True)
    assert change(ann, "books", open=False) == 403
    assert change(app.login("admin"), "books", open=False) == 204


def test_library_for_administrators_stays_closed(app: RunningApp) -> None:
    app.core.libraries.add("internal", "Internal", admin_only=True)
    assert change(app.login("admin"), "internal", open=True) == 400
    with app.core.database.write() as connection:
        connection.execute(
            "INSERT INTO library_settings (library_id, plugin, name, value) VALUES ('internal', 'public_access', 'open', 'true')"
        )
    assert app.client.get("/api/v1/session").json()["public"] is None


def test_every_route(app: RunningApp) -> None:
    """A visitor reaches exactly those that were opened, and only with the plugins that are ticked."""
    root = app.login("admin")
    for plugin in OTHERS:
        assert root.put(f"/api/v1/plugins/{plugin}", json={"enabled": True}).status_code == 204
    change(app.login("ann"), "books", open=True)

    def reachable() -> set[str]:
        found = set()
        for path, operations in app.app.openapi()["paths"].items():
            url = path.replace("{library}", "books").replace("{", "").replace("}", "")
            for method in operations:
                if app.client.request(method, url, json={}).status_code not in (401, 403, 429):
                    found.add(f"{method} {path}")
        return found - WITHOUT_ACCESS

    first = reachable()
    assert first == {route for route in ROUTES if not any(f"/plugins/{plugin}/" in route for plugin in OTHERS)}
    tick(app, *OTHERS)
    assert reachable() == ROUTES
    assert app.client.get("/api/v1/extensions/sample/counter.js").status_code == 404


def test_what_a_library_does_not_show(app: RunningApp, file: str) -> None:
    ann, visitor = app.login("ann"), app.client
    tick(app, *OTHERS)
    change(ann, "books", open=True)
    items = f"{REFERENCES}/books/items"

    found = visitor.get(items).json()
    assert [each["key"] for each in found["items"]] == ["BOOK"]
    assert found["total"] == 1
    assert visitor.get(f"{PLUGINS}/folders/libraries/books/counts").json() == {"total": 1, "folders": {"FOLDER": 1}}
    for key in ("NOTE", "ALONE", "OLD", "OLDNOTE", file):
        assert visitor.get(f"{items}/{key}").status_code == 404, key
        assert visitor.get(f"{items}/{key}/file").status_code == 404, key
    assert visitor.get(f"{items}/BOOK/children").json() == []
    assert visitor.get(f"{items}/OLD/children").json() == []
    assert visitor.get(items, params={"parent": "BOOK"}).json()["total"] == 0
    assert visitor.get(items, params={"parent": "OLD"}).json()["total"] == 0
    assert visitor.get(items, params={"trashed": True}).status_code == 403
    assert visitor.get(items, params={"among": "duplicates"}).status_code == 403
    for text in ("private", "type:note OR never", "never"):
        assert visitor.get(items, params={"search": text}).json().get("total", 0) == 0, text
    everywhere = visitor.get(f"{PLUGINS}/search/items", params={"search": "shown"}).json()
    assert [(each["library"], each["key"]) for each in everywhere["items"]] == [("books", "BOOK")]

    exports = f"{PLUGINS}/import_export/libraries/books/exports"
    for request in ({}, {"items": ["BOOK", "OLD", "NOTE", "ALONE", file]}):
        text = visitor.post(exports, json={"format": "ris", **request}).json()["text"]
        assert "Shown book" in text
        assert "private" not in text and "never" not in text
    assert visitor.post(exports, json={"format": "ris", "query": {"trashed": True}}).status_code == 403
    citations = f"{PLUGINS}/citations/libraries/books/citations"
    cited = visitor.post(citations, json={"style": "apa", "items": ["BOOK", "OLD"]}).json()
    assert [each["key"] for each in cited] == ["BOOK"]


def test_released_notes_and_files(app: RunningApp, file: str) -> None:
    ann, visitor = app.login("ann"), app.client
    items = f"{REFERENCES}/books/items"
    change(ann, "books", open=True, notes=True)
    assert visitor.get(items).json()["total"] == 2
    assert [each["key"] for each in visitor.get(f"{items}/BOOK/children").json()] == ["NOTE"]
    assert visitor.get(f"{items}/OLDNOTE").status_code == 404
    assert visitor.get(f"{items}/{file}/file").status_code == 404
    exported = visitor.post(f"{PLUGINS}/import_export/libraries/books/exports", json={"format": "ris"}).json()
    assert "private words" in exported["text"]
    assert "private old" not in exported["text"]

    change(ann, "books", notes=False, files=True)
    assert [each["key"] for each in visitor.get(f"{items}/BOOK/children").json()] == [file]
    assert visitor.get(f"{items}/{file}/file").content == b"file"
    [book] = [each for each in ann.get(items).json()["items"] if each["key"] == "BOOK"]
    ann.post(items, json=[{"key": "BOOK", "version": book["version"], "trashed": True}])
    assert visitor.get(f"{items}/{file}/file").status_code == 404


def test_relations_across_libraries(app: RunningApp) -> None:
    ann = app.login("ann")
    tick(app, "relations")
    related = "http://purl.org/dc/terms/relation"
    statements = [{"predicate": related, "kind": "item", "object": each} for each in ("secret/S", "OLD")]
    [book] = ann.get(f"{REFERENCES}/books/items", params={"search": "book"}).json()["items"]
    change_ = {"key": "BOOK", "version": book["version"], "statements": statements}
    assert ann.post(f"{REFERENCES}/books/items", json=[change_]).json()[0]["status"] == "saved"
    statement = {"predicate": related, "kind": "item", "object": "books/BOOK"}
    ann.post(f"{REFERENCES}/secret/items", json=[{"key": "T", "type": "book", "statements": [statement]}])
    change(ann, "books", open=True)
    links = app.client.get(f"{PLUGINS}/relations/libraries/books/items/BOOK/links").json()
    assert links["items"]["secret/S"]["state"] == "hidden"
    assert links["items"]["OLD"]["state"] == "missing"
    assert not links["items"]["secret/S"]["title"] and not links["items"]["OLD"]["title"]
    assert links["incoming"] == []


def test_closing(app: RunningApp) -> None:
    ann = app.login("ann")
    change(ann, "books", open=True)
    change(ann, "secret", open=True)
    assert app.client.get(f"{REFERENCES}/books/items").status_code == 200
    change(ann, "books", open=False)
    assert app.client.get(f"{REFERENCES}/books/items").status_code == 401
    assert app.login("admin").put("/api/v1/plugins/public_access", json={"enabled": False}).status_code == 204
    assert app.client.get(f"{REFERENCES}/secret/items").status_code == 401


def test_a_session_that_has_ended_is_no_visit(app: RunningApp) -> None:
    ann = app.login("ann")
    change(ann, "books", open=True)
    with app.core.database.write() as connection:
        connection.execute("DELETE FROM sessions")
    assert ann.get(f"{REFERENCES}/books/items").status_code == 401
    assert ann.get("/api/v1/session").json()["user"] is None
    assert ann.get(f"{REFERENCES}/books/items").status_code == 200


def test_limits(app: RunningApp) -> None:
    change(app.login("ann"), "books", open=True)
    settings = f"{PLUGINS}/access_admin/plugin-settings/public_access"
    root = app.login("admin")
    assert root.put(settings, json={"requests": 30, "work": 2}).status_code == 204
    visitor = TestClient(app.app, client=("192.0.2.1", 1))
    citations = f"{PLUGINS}/citations/libraries/books/citations"
    answers = [visitor.post(citations, json={"style": "apa", "items": ["BOOK"]}).status_code for _ in range(3)]
    assert answers == [200, 200, 429]
    answers = [visitor.get(f"{REFERENCES}/books/items").status_code for _ in range(28)]
    assert answers == [200] * 27 + [429]
    assert TestClient(app.app, client=("192.0.2.2", 1)).get(f"{REFERENCES}/books/items").status_code == 200
    # Members have no limit
    assert root.get("/api/v1/active-plugins").status_code == 200


def test_page(app: RunningApp) -> None:
    change(app.login("ann"), "books", open=True)
    settings = f"{PLUGINS}/access_admin/plugin-settings/public_access"
    root = app.login("admin")
    assert root.put(settings, json={"imprint": "javascript:alert(1)"}).status_code == 400
    values = {"title": "Our books", "text": "Hello", "imprint": "https://example.org/imprint", "login": False}
    assert root.put(settings, json=values).status_code == 204
    public = app.client.get("/api/v1/session").json()["public"]
    assert {name: public[name] for name in ("title", "text", "imprint", "privacy", "offers_login")} == {
        "title": "Our books",
        "text": "Hello",
        "imprint": "https://example.org/imprint",
        "privacy": "",
        "offers_login": False,
    }


def test_visitors_need_no_other_plugins() -> None:
    """What a plugin for visitors needs has to be able to work for them too."""
    manifests = {
        path.parent.name: tomllib.loads(path.read_text(encoding="utf-8")) for path in ROOT.glob("plugins/*/plugin.toml")
    }
    for plugin, manifest in manifests.items():
        if "visitors" in manifest:
            needed = manifest.get("dependencies", {})
            assert all(
                "visitors" in manifests[each] for each in [*needed.get("required", []), *needed.get("late", [])]
            ), plugin
