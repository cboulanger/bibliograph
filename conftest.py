"""Fixtures for the tests of the core and of all plugins."""

from collections.abc import Callable, Iterator
from contextlib import ExitStack
from pathlib import Path

import pytest
from bibliograph.testing import RunningApp, make_app
from fastapi.testclient import TestClient

StartApp = Callable[..., RunningApp]


@pytest.fixture
def start_app(tmp_path: Path) -> Iterator[StartApp]:
    """Starts an application with the given plugins, see `make_app`. All of one test share their data directory."""
    with ExitStack() as stack:

        def start(
            *plugins: str, plugin_dirs: tuple[Path, ...] | None = None, docs_dir: Path | None = None
        ) -> RunningApp:
            app = make_app(tmp_path / "data", *plugins, plugin_dirs=plugin_dirs, docs_dir=docs_dir)
            return RunningApp(app, stack.enter_context(TestClient(app)))

        yield start
