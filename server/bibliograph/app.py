"""The FastAPI application. Only the health check and the compiled client until the core is implemented."""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

DEFAULT_CLIENT_DIR = Path(__file__).parents[2] / "client" / "compiled" / "build"


class Health(BaseModel):
    """Answer of the health check."""

    status: str


def create_app(client_dir: Path | None = None) -> FastAPI:
    """Create the application.

    Args:
        client_dir: Output directory of the qooxdoo compiler, served at `/`. Defaults to the environment variable
            `BIBLIOGRAPH_CLIENT_DIR`, then to the build target. If it does not exist, only the API is available.
    """
    client_dir = client_dir or Path(os.environ.get("BIBLIOGRAPH_CLIENT_DIR", DEFAULT_CLIENT_DIR))
    app = FastAPI(title="Bibliograph")

    @app.get("/api/v1/health")
    def health() -> Health:
        return Health(status="ok")

    if client_dir.is_dir():
        app.mount("/", StaticFiles(directory=client_dir, html=True), name="client")
    return app
