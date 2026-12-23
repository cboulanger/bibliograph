from pathlib import Path

from bibliograph.app import create_app
from fastapi.testclient import TestClient


def test_health(tmp_path: Path) -> None:
    response = TestClient(create_app(tmp_path)).get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_serves_the_client(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("client")
    assert TestClient(create_app(tmp_path)).get("/").text == "client"


def test_starts_without_a_compiled_client(tmp_path: Path) -> None:
    client = TestClient(create_app(tmp_path / "missing"))
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/").status_code == 404
