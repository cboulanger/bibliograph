import logging
from collections.abc import Iterator
from typing import Any

import pytest
from bibliograph.access import Right, User
from bibliograph.errors import Forbidden, InvalidRequest, SecretRequired, ServiceUnavailable
from bibliograph.inference_api import Inference, LanguageModel
from bibliograph.library_settings import LibrarySettings
from bibliograph.plugin_settings import PluginSettings
from bibliograph.testing import RunningApp
from fastapi.testclient import TestClient
from inference_kit.testing import FakeService

from conftest import StartApp

URL = "/api/v1/plugins/inference"
MODEL = "endpoint-local/small"

Json = dict[str, Any]


@pytest.fixture
def service() -> Iterator[FakeService]:
    with FakeService(answer='Here: [{"title": "One"}, {"title": "Two"}]', models=("small", "large")) as service:
        yield service


@pytest.fixture
def app(start_app: StartApp) -> RunningApp:
    app = start_app()
    app.add_user("ann", "books", Right.EDIT)
    app.add_user("bob", "books", Right.VIEW)
    return app


@pytest.fixture
def admin(app: RunningApp) -> TestClient:
    return app.login("admin")


def add_service(admin: TestClient, service: FakeService, **more: str | bool | int) -> None:
    values = {"name": "Local", "address": service.address, **more}
    response = admin.post(f"{URL}/services/endpoints", json={"values": values})
    assert response.status_code == 204, response.text


def allow(app: RunningApp, allowed: bool = True) -> None:
    [settings] = [each for plugin, each in app.core.services.all(LibrarySettings) if plugin == "inference"]
    settings.change("books", {"allowed": allowed})


def change_settings(app: RunningApp, **values: str | bool) -> None:
    [settings] = [each for plugin, each in app.core.services.all(PluginSettings) if plugin == "inference"]
    settings.change({name.replace("__", "."): value for name, value in values.items()})


def user(app: RunningApp, name: str) -> User:
    return app.core.access.find_user(name)


def model(app: RunningApp, name: str) -> LanguageModel:
    return app.core.services.one(Inference).model(user(app, name), "books", "test")


def names(client: TestClient) -> list[str]:
    return [each["id"] for each in client.get(f"{URL}/models").json()["models"] if each["id"].startswith("endpoint")]


def store_key(client: TestClient, service: str, value: str) -> None:
    assert client.put(f"/api/v1/secrets/inference.{service}", json={"value": value}).status_code == 204


def test_ask_a_model(app: RunningApp, admin: TestClient, service: FakeService) -> None:
    add_service(admin, service)
    with pytest.raises(Forbidden):
        model(app, "ann")
    allow(app)
    with pytest.raises(InvalidRequest, match="choose a language model"):
        model(app, "ann")

    assert admin.put(f"{URL}/default", json={"model": MODEL}).status_code == 204
    used = model(app, "ann")
    assert used.label == "Local/small"
    assert not used.reads_pdf
    assert used.ask_for_list("Read this", "Some text") == [{"title": "One"}, {"title": "Two"}]
    assert service.requests[-1].body["model"] == "small"

    allow(app, False)
    with pytest.raises(Forbidden):
        model(app, "ann")


def test_who_may_use_which_model(app: RunningApp, admin: TestClient, service: FakeService) -> None:
    ann = app.login("ann")
    add_service(admin, service)
    assert names(admin) == ["endpoint-local/large", MODEL]
    assert names(ann) == []
    assert ann.put(f"{URL}/choice", json={"model": MODEL}).status_code == 400
    assert ann.put(f"{URL}/default", json={"model": MODEL}).status_code == 403

    admin.put(f"{URL}/default", json={"model": MODEL})
    assert names(ann) == [MODEL]
    change_settings(app, free="LARGE")
    assert names(ann) == ["endpoint-local/large", MODEL]
    assert ann.put(f"{URL}/choice", json={"model": "endpoint-local/large"}).status_code == 204
    allow(app)
    assert model(app, "ann").label == "Local/large"

    change_settings(app, without="large")
    assert names(admin) == [MODEL]
    with pytest.raises(InvalidRequest, match="cannot use"):
        model(app, "ann")
    assert ann.put(f"{URL}/choice", json={"model": None}).status_code == 204
    assert model(app, "ann").label == "Local/small"
    change_settings(app, only="other")
    assert names(admin) == []
    change_settings(app, only="", endpoints__enabled=False)
    assert names(admin) == []


def test_keys(app: RunningApp, admin: TestClient, service: FakeService) -> None:
    ann = app.login("ann")
    add_service(admin, service, key="shared")
    store_key(admin, "inference-endpoint-local.shared", "for all")
    assert admin.put(f"{URL}/default", json={"model": MODEL}).status_code == 204
    allow(app)
    model(app, "ann").ask("a", "b")
    assert service.requests[-1].headers["authorization"] == "Bearer for all"

    # A new service with the same name must not receive the old key
    assert admin.delete(f"{URL}/services/endpoints/local").status_code == 204
    assert admin.delete(f"{URL}/services/endpoints/local").status_code == 404
    add_service(admin, service, key="shared")
    model(app, "ann").ask("a", "b")
    assert "authorization" not in service.requests[-1].headers
    admin.delete(f"{URL}/services/endpoints/local")

    add_service(admin, service, key="user")
    with pytest.raises(SecretRequired) as raised:
        model(app, "ann")
    assert raised.value.details["can_store"]
    [problem] = [each for each in ann.get(f"{URL}/models").json()["problems"] if each["provider"] == "Local"]
    assert problem["needs_key"]
    store_key(ann, "inference-endpoint-local", "ann's")
    # With a key of their own, users may use everything
    assert names(ann) == ["endpoint-local/large", MODEL]
    model(app, "ann").ask("a", "b")
    assert service.requests[-1].headers["authorization"] == "Bearer ann's"


def test_services_of_providers(app: RunningApp, admin: TestClient) -> None:
    def services() -> set[str]:
        return {each["id"] for each in admin.get("/api/v1/secrets").json() if each["id"].startswith("inference.")}

    assert {"inference.anthropic", "inference.anthropic.shared"} <= services()
    change_settings(app, anthropic__enabled=False)
    assert not any("anthropic" in service for service in services())
    [problem] = [
        each for each in admin.get(f"{URL}/models").json()["problems"] if each["provider"] == "KISSKI Academic Cloud"
    ]
    assert problem["needs_key"]


def test_usage(app: RunningApp, admin: TestClient, service: FakeService) -> None:
    ann = app.login("ann")
    add_service(admin, service)
    admin.put(f"{URL}/default", json={"model": MODEL})
    allow(app)
    model(app, "ann").ask("a", "b")
    model(app, "ann").ask("a", "b")
    model(app, "admin").ask("a", "b")
    expected = {"provider": "endpoint-local", "model": "small", "failed": 0, "own_key": False}
    own = {**expected, "user": "ann", "calls": 2, "input_tokens": 24, "output_tokens": 6}
    assert ann.get(f"{URL}/usage").json() == [own]
    everybody = admin.get(f"{URL}/usage", params={"everybody": True}).json()
    assert [each["calls"] for each in everybody] == [2, 1]
    assert ann.get(f"{URL}/usage", params={"everybody": True}).status_code == 403


def test_errors_tell_neither_address_nor_key(
    app: RunningApp, admin: TestClient, service: FakeService, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, "bibliograph")
    add_service(admin, service)
    admin.put(f"{URL}/default", json={"model": MODEL})
    allow(app)
    used = model(app, "ann")
    service.refusals.append((400, {}, {"error": {"message": "Too long"}}))
    with pytest.raises(ServiceUnavailable) as raised:
        used.ask("a", "b")
    assert "127.0.0.1" not in raised.value.message
    [row] = app.login("ann").get(f"{URL}/usage").json()
    assert row["failed"] == 1
    service.answer = "I cannot do that"
    with pytest.raises(ServiceUnavailable, match="cannot be read"):
        used.ask_for_list("a", "b")


def test_services_of_administrators(app: RunningApp, admin: TestClient, service: FakeService) -> None:
    add_service(admin, service)
    [listed] = admin.get(f"{URL}/services").json()
    assert [entry["id"] for entry in listed["entries"]] == ["local"]
    assert {field["id"] for field in listed["fields"]} >= {"name", "address", "key"}
    for values in ({"name": "", "address": service.address}, {"name": "x", "address": "file:///etc/passwd"}):
        assert admin.post(f"{URL}/services/endpoints", json={"values": values}).status_code == 400
    assert admin.post(f"{URL}/services/unknown", json={"values": {}}).status_code == 404
    assert app.login("ann").get(f"{URL}/services").status_code == 403


def test_permission(app: RunningApp) -> None:
    bob = app.login("bob")
    assert bob.get(f"{URL}/libraries/books/permission").json() == {"allowed": False}
    allow(app)
    assert bob.get(f"{URL}/libraries/books/permission").json() == {"allowed": True}
