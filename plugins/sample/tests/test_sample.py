import time

from bibliograph.access import Right

from conftest import StartApp

NOTES = "/api/v1/plugins/sample/libraries/books/notes"


def test_notes(start_app: StartApp) -> None:
    app = start_app("sample")
    editor = app.add_user("ann", "books", Right.EDIT)
    viewer = app.add_user("bob", "books", Right.VIEW)
    stranger = app.add_user("eve")

    assert editor.post(NOTES, json={"text": "First"}).status_code == 201
    assert viewer.post(NOTES, json={"text": "Second"}).status_code == 403
    assert viewer.get(NOTES).json() == [{"id": 1, "author": "ann", "text": "First"}]
    assert stranger.get(NOTES).status_code == 404
    assert editor.post(NOTES, json={"text": ""}).status_code == 422


def test_notes_survive_switching_off(start_app: StartApp) -> None:
    app = start_app("sample")
    editor = app.add_user("ann", "books", Right.EDIT)
    editor.post(NOTES, json={"text": "First"})
    admin = app.login("admin")
    admin.put("/api/v1/plugins/sample", json={"enabled": False})
    assert editor.get(NOTES).status_code == 404
    admin.put("/api/v1/plugins/sample", json={"enabled": True})
    assert len(editor.get(NOTES).json()) == 1


def test_missing_secret(start_app: StartApp) -> None:
    user = start_app("sample").add_user("ann")
    url = "/api/v1/plugins/sample/signature?text=x"
    response = user.get(url)
    assert response.status_code == 428
    assert response.json()["service"] == "sample.signature"
    assert user.put("/api/v1/secrets/sample.signature", json={"value": "key"}).status_code == 204
    assert len(user.get(url).json()) == 16
    [service] = [each for each in user.get("/api/v1/secrets").json() if each["id"] == "sample.signature"]
    assert service["stored"] and "key" not in service.values()


def test_job(start_app: StartApp) -> None:
    user = start_app("sample").add_user("ann", "books", Right.EDIT)
    for text in ("one", "three"):
        user.post(NOTES, json={"text": text})
    job = user.post(NOTES.replace("notes", "count")).json()
    deadline = time.monotonic() + 10
    while (current := user.get(f"/api/v1/jobs/{job['id']}").json())["status"] != "done":
        assert time.monotonic() < deadline, current
        time.sleep(0.05)
    assert current["result"] == {"letters": 8}


def test_settings_for_the_installation(start_app: StartApp) -> None:
    app = start_app("sample")
    editor, admin = app.add_user("ann", "books", Right.EDIT), app.login("admin")
    url = "/api/v1/plugins/access_admin/plugin-settings"
    assert editor.get(url).status_code == editor.put(f"{url}/sample", json={}).status_code == 403
    [settings] = [each for each in admin.get(url).json() if each["plugin"] == "sample"]
    assert settings["values"] == {"longest_note": 1000}
    assert admin.put(f"{url}/sample", json={"longest_note": "3"}).status_code == 400
    assert admin.put(f"{url}/sample", json={"longest_note": 3}).status_code == 204
    assert editor.post(NOTES, json={"text": "long"}).status_code == 400
    assert admin.post(f"{url}/sample/check").status_code == 404


def test_delete_all_secrets(start_app: StartApp) -> None:
    app = start_app("sample")
    ann, bob = app.add_user("ann"), app.add_user("bob")
    for user in (ann, bob):
        user.put("/api/v1/secrets/sample.signature", json={"value": "key"})
    assert ann.delete("/api/v1/secrets").json() == {"deleted": 1}
    for user, expected in ((ann, []), (bob, ["sample.signature"])):
        services = user.get("/api/v1/secrets").json()
        assert [service["id"] for service in services if service["stored"]] == expected
