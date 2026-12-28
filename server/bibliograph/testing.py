"""Helpers for the tests of the core and of plugins. Fixtures that use them are in `conftest.py`."""

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from pathlib import Path

import httpx2
from fastapi import FastAPI
from fastapi.testclient import TestClient

from bibliograph.access import Right, User
from bibliograph.app import create_app
from bibliograph.config import Settings
from bibliograph.core import Core

PASSWORD = "correct horse"


@dataclass
class RunningApp:
    """A running application with an empty data directory. The administrator is `admin`."""

    app: FastAPI
    client: TestClient
    """Without a session"""

    @property
    def core(self) -> Core:
        """The core, to prepare data and to look at results."""
        core: Core = self.app.state.core
        return core

    def login(self, username: str) -> TestClient:
        """A client with a session of this user, who has to exist and to have the usual password."""
        client = TestClient(self.app)
        response = client.post("/api/v1/session", json={"username": username, "password": PASSWORD})
        assert response.status_code == 200, response.text
        return client

    def add_user(self, username: str, library: str = "", right: Right | None = None) -> TestClient:
        """Create a user, give them a right to a library, and log them in.

        Args:
            username: Login name
            library: ID of a library. It is created with a project of the same name if it does not exist
            right: Role in that project
        """
        user = self.core.access.add_user(username, PASSWORD)
        if library:
            self.add_member(library, user, right)
        return self.login(username)

    def add_member(self, library: str, user: User, right: Right | None) -> None:
        """Give a user a right to a library, see `add_user`."""
        access = self.core.access
        if library not in [existing.id for existing in self.core.libraries.list()]:
            self.core.libraries.add(library, library)
            access.set_library(access.add_project(library).id, library)
        access.set_member(access.find_project(library).id, user.id, right)

    def settle(self) -> None:
        """Wait until all event handlers have finished."""
        assert self.client.portal is not None
        self.client.portal.call(self.core.events.settled)


def recorded_answers(plugin_dirs: Iterable[Path]) -> Callable[[httpx2.Request], httpx2.Response]:
    """Answers instead of other services, for `core.web.answer_with`.

    They are in the files `tests/web.json` of the plugins: an object with the address without its parameters as key, and
    the answer as value. An answer is a text such as XML, or else JSON. All other addresses are not found.
    """
    answers: dict[str, object] = {}
    for directory in plugin_dirs:
        for file in sorted(directory.glob("*/tests/web.json")):
            answers |= json.loads(file.read_text(encoding="utf-8"))

    def answer(request: httpx2.Request) -> httpx2.Response:
        found = answers.get(str(request.url).partition("?")[0])
        if found is None:
            return httpx2.Response(404)
        return httpx2.Response(200, text=found) if isinstance(found, str) else httpx2.Response(200, json=found)

    return answer


def make_app(
    data_dir: Path, *plugins: str, plugin_dirs: tuple[Path, ...] | None = None, docs_dir: Path | None = None
) -> FastAPI:
    """Create an application without a compiled client.

    Args:
        data_dir: Directory for the data
        plugins: Optional plugins to switch on
        plugin_dirs: Where plugins are, by default those of the repository
        docs_dir: Where the documentation is, by default that of the repository
    """
    settings = Settings(
        data_dir=data_dir,
        client_dir=data_dir / "no-client",
        enabled_plugins=frozenset(plugins),
        admin_password=PASSWORD,
    )
    if plugin_dirs is not None:
        settings = replace(settings, plugin_dirs=plugin_dirs)
    if docs_dir is not None:
        settings = replace(settings, docs_dir=docs_dir)
    app = create_app(settings)
    # No test depends on services in the internet
    app.state.core.web.answer_with(recorded_answers(settings.plugin_dirs))
    return app


def simple_pdf(*pages: str) -> bytes:
    """A PDF with a line of text on each page, which can be longer than the page. A page without text is empty."""
    page_numbers = [4 + 2 * index for index in range(len(pages))]
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Count {len(pages)} /Kids [{' '.join(f'{number} 0 R' for number in page_numbers)}] >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    for number, text in zip(page_numbers, pages, strict=True):
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        content = f"BT /F1 10 Tf 20 700 Td ({safe}) Tj ET" if text else ""
        size = len(content.encode("cp1252"))
        resources = "/MediaBox [0 0 600 800] /Resources << /Font << /F1 3 0 R >> >>"
        objects.append(f"<< /Type /Page /Parent 2 0 R {resources} /Contents {number + 1} 0 R >>")
        objects.append(f"<< /Length {size} >>\nstream\n{content}\nendstream")
    result = b"%PDF-1.4\n"
    places = []
    for number, each in enumerate(objects, start=1):
        places.append(len(result))
        result += f"{number} 0 obj\n{each}\nendobj\n".encode("cp1252")
    entries = "".join(f"{place:010} 00000 n \n" for place in places)
    end = f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{len(result)}\n%%EOF\n"
    return result + f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n{entries}{end}".encode()
