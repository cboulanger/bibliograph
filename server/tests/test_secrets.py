from pathlib import Path

import pytest
from bibliograph.access import User
from bibliograph.database import Database
from bibliograph.errors import Conflict, Forbidden, InvalidRequest, NotFound, SecretRequired
from bibliograph.schema import APP_MIGRATIONS
from bibliograph.secret_store import SecretScope, SecretService, SecretStore
from cryptography.fernet import Fernet

ANN = User("1", "ann", "Ann", "", is_admin=False)
ADMIN = User("2", "admin", "Admin", "", is_admin=True)


def make_store(directory: Path, key: str = "") -> SecretStore:
    store = SecretStore(Database(directory / "app.db", lambda: APP_MIGRATIONS), directory, key)
    store.register(SecretService("own", {"en": "Own"}))
    store.register(SecretService("shared", {"en": "Shared"}, SecretScope.INSTALLATION))
    return store


def test_secrets_of_users_and_of_the_installation(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.set("own", ANN, "ann's key")
    assert store.get("own", ANN) == "ann's key"
    with pytest.raises(SecretRequired) as raised:
        store.get("own", ADMIN)
    assert raised.value.details["can_store"]

    with pytest.raises(SecretRequired) as raised:
        store.get("shared", ANN)
    assert not raised.value.details["can_store"]
    with pytest.raises(Forbidden):
        store.set("shared", ANN, "key")
    store.set("shared", ADMIN, "shared key")
    assert store.get("shared", ANN) == store.get("shared", None) == "shared key"

    store.delete("own", ANN)
    assert not store.has("own", ANN)
    with pytest.raises(InvalidRequest):
        store.set("own", ANN, " ")
    with pytest.raises(NotFound):
        store.set("unknown", ANN, "key")


def test_values_are_encrypted(tmp_path: Path) -> None:
    make_store(tmp_path).set("own", ANN, "plain-text")
    assert (tmp_path / "secrets.key").stat().st_mode & 0o777 == 0o600
    for file in tmp_path.glob("app.db*"):
        assert b"plain-text" not in file.read_bytes()
    assert make_store(tmp_path).get("own", ANN) == "plain-text"
    with pytest.raises(Conflict):
        make_store(tmp_path, Fernet.generate_key().decode()).get("own", ANN)


def test_key_file_apart_from_the_data(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    data, key_file = tmp_path / "data", tmp_path / "keys" / "secrets.key"
    data.mkdir()

    def store() -> SecretStore:
        store = SecretStore(Database(data / "app.db", lambda: APP_MIGRATIONS), data, "", key_file)
        store.register(SecretService("own", {"en": "Own"}))
        return store

    store().set("own", ANN, "value")
    assert store().get("own", ANN) == "value"
    assert key_file.stat().st_mode & 0o777 == 0o600
    assert not (data / "secrets.key").exists()
    assert not caplog.records


def test_key_from_the_environment(tmp_path: Path) -> None:
    make_store(tmp_path, Fernet.generate_key().decode()).set("own", ANN, "value")
    assert not (tmp_path / "secrets.key").exists()


def test_delete_all_secrets_of_a_user(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.register(SecretService("gone", {"en": "Gone"}))
    for service in ("own", "gone"):
        store.set(service, ANN, "ann's key")
        store.set(service, ADMIN, "admin's key")
    store.set("shared", ADMIN, "shared key")
    store.set_for_library("own", "books", "library's key")
    store.unregister("gone")
    assert store.delete_all(ANN) == 2
    assert store.delete_all(ANN) == 0
    store.register(SecretService("gone", {"en": "Gone"}))
    assert not store.has("own", ANN) and not store.has("gone", ANN)
    assert store.get("own", ADMIN) == store.get("gone", ADMIN) == "admin's key"
    assert store.get("shared", ANN) == "shared key"
    assert store.get_for_library("own", "books") == "library's key"
