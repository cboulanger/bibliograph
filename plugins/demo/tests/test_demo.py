"""The example libraries of the guided tour."""

from fastapi.testclient import TestClient

from conftest import StartApp

DEMO = "/api/v1/plugins/demo"


def items_of(client: TestClient, library: str, *keys: str) -> list[dict[str, object]]:
    items = [client.get(f"/api/v1/plugins/references/libraries/{library}/items/{key}") for key in keys]
    return [item.json() for item in items]


def change(client: TestClient, library: str, item: dict[str, object]) -> None:
    [result] = client.post(f"/api/v1/plugins/references/libraries/{library}/items", json=[item]).json()
    assert result["status"] == "saved", result


def test_plugin_is_off_by_default(start_app: StartApp) -> None:
    app = start_app()
    assert "demo" not in [plugin["id"] for plugin in app.add_user("ann").get("/api/v1/active-plugins").json()]


def test_every_user_has_own_libraries(start_app: StartApp) -> None:
    app = start_app("demo")
    ann, bob = app.add_user("ann"), app.add_user("bob")
    mine = ann.post(f"{DEMO}/libraries").json()
    assert ann.post(f"{DEMO}/libraries").json() == mine
    session = ann.get("/api/v1/session").json()
    assert {library["id"]: library["name"] for library in session["libraries"]} == {
        mine["library"]: "Living law (ann)",
        mine["second"]: "Seminar reader (ann)",
    }
    assert [project["id"] for project in session["projects"]] == [mine["project"]]
    other = bob.post(f"{DEMO}/libraries").json()
    assert not set(other.values()) & set(mine.values())
    assert ann.get(f"/api/v1/plugins/references/libraries/{other['library']}").status_code == 404


def test_content(start_app: StartApp) -> None:
    ann = start_app("demo").add_user("ann")
    library = ann.post(f"{DEMO}/libraries").json()["library"]
    folders = ann.get(f"/api/v1/plugins/folders/libraries/{library}/folders").json()
    assert [folder["key"] for folder in folders] == ["CLASSICS", "CONSCIOU", "PLURALIS", "TRANSPLA"]
    children = ann.get(f"/api/v1/plugins/references/libraries/{library}/items/EHRL1913/children").json()
    assert sorted(child["key"] for child in children) == ["FILE1913", "NOTE1913"]


def test_libraries_are_created_again(start_app: StartApp) -> None:
    app = start_app("demo")
    ann = app.add_user("ann")
    first = ann.post(f"{DEMO}/libraries").json()
    app.core.libraries.delete(first["second"])
    second = ann.post(f"{DEMO}/libraries").json()
    assert not set(first.values()) & set(second.values())
    third = ann.post(f"{DEMO}/libraries/reset").json()
    assert not set(second.values()) & set(third.values())
    assert {each.id for each in app.core.libraries.list()} == {third["library"], third["second"]}
    assert len(app.core.access.projects()) == 1


def test_names_that_exist_get_a_number(start_app: StartApp) -> None:
    app = start_app("demo")
    app.core.libraries.add("mine", "living law (ann)")
    app.core.access.add_project("Examples (ann)")
    ann = app.add_user("ann")
    ann.post(f"{DEMO}/libraries")
    names = [library["name"] for library in ann.get("/api/v1/session").json()["libraries"]]
    assert names == ["Living law (ann) 2", "Seminar reader (ann)"]


def test_items_are_restored(start_app: StartApp) -> None:
    ann = start_app("demo").add_user("ann")
    assert ann.post(f"{DEMO}/items/restore", json={"keys": ["EHRL1913"]}).status_code == 204
    library = ann.post(f"{DEMO}/libraries").json()["library"]
    keys = ("EHRL1913", "DUPL1988", "D8090271")
    before = items_of(ann, library, *keys)
    change(ann, library, {"key": keys[0], "version": before[0]["version"], "fields": {"title": "?", "url": "x"}})
    change(ann, library, {"key": keys[1], "version": before[1]["version"], "trashed": True})
    change(ann, library, {"key": keys[2], "version": before[2]["version"], "fields": {"title": "Mine"}})
    response = ann.post(f"{DEMO}/items/restore", json={"keys": [*keys[:2], "UNKNOWN"]})
    assert response.status_code == 204
    after = items_of(ann, library, *keys)
    for old, new in zip(before[:2], after[:2], strict=True):
        assert {**new, "version": 0, "modified": ""} == {**old, "version": 0, "modified": ""}
    assert after[2]["fields"]["title"] == "Mine"  # type: ignore[index]


def test_deleted_items_come_back(start_app: StartApp) -> None:
    ann = start_app("demo").add_user("ann")
    library = ann.post(f"{DEMO}/libraries").json()["library"]
    [item] = items_of(ann, library, "DUPL1988")
    path = f"/api/v1/plugins/references/libraries/{library}"
    response = ann.post(f"{path}/deleted-items", json={"DUPL1988": item["version"]})
    assert response.status_code == 200, response.text
    assert ann.get(f"{path}/items/DUPL1988").status_code == 404
    assert ann.post(f"{DEMO}/items/restore", json={"keys": ["DUPL1988"]}).status_code == 204
    assert ann.get(f"{path}/items/DUPL1988").status_code == 200
