from conftest import StartApp

URL = "/api/v1/plugins/preferences/values"
DEFAULTS = "/api/v1/plugins/preferences/defaults"


def test_each_user_has_own_values(start_app: StartApp) -> None:
    app = start_app("preferences")
    ann, bob = app.add_user("ann"), app.add_user("bob")
    values = {"preferences.language": "de", "other.list": ["a", 1]}
    assert ann.put(URL, json={"values": values}).status_code == 204
    assert ann.get(URL).json() == {"own": values, "defaults": {}}
    assert bob.get(URL).json()["own"] == {}
    assert ann.put(URL, json={"values": {"preferences.language": "en", "other.list": None}}).status_code == 204
    assert ann.get(URL).json()["own"] == {"preferences.language": "en"}


def test_limits(start_app: StartApp) -> None:
    app = start_app("preferences")
    ann = app.add_user("ann")
    assert ann.put(URL, json={"values": {"a": "x" * 30_000}}).status_code == 400
    for start in range(0, 1000, 100):
        values = {f"key{start + number}": 1 for number in range(100)}
        assert ann.put(URL, json={"values": values}).status_code == 204
    assert ann.put(URL, json={"values": {"one more": 1}}).status_code == 400
    assert len(ann.get(URL).json()["own"]) == 1000


def test_defaults_for_all_users(start_app: StartApp) -> None:
    app = start_app("preferences")
    admin, ann = app.login("admin"), app.add_user("ann")
    assert ann.put(DEFAULTS, json={"values": {"a": 1}}).status_code == 403
    assert admin.put(DEFAULTS, json={"values": {"a": 1, "b": 2}}).status_code == 204
    assert admin.put(DEFAULTS, json={"values": {"b": None, "c": 3}}).status_code == 204
    assert ann.get(URL).json() == {"own": {}, "defaults": {"a": 1, "c": 3}}
    assert admin.put(DEFAULTS, json={"values": {"a": "x" * 30_000}}).status_code == 400
