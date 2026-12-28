"""Starts the server for the screenshots of the manual, with a small library about the history of books."""

import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

import httpx2
import uvicorn
from bibliograph.access import Right
from bibliograph.app import create_app
from bibliograph.config import Settings
from bibliograph.core import Core

PASSWORD = "correct horse"

CROSSREF = [
    {
        "DOI": "10.1126/science.159.3810.56",
        "type": "journal-article",
        "title": ["The Matthew Effect in Science"],
        "container-title": ["Science"],
        "author": [{"given": "Robert K.", "family": "Merton"}],
        "issued": {"date-parts": [[1968, 1, 5]]},
        "volume": "159",
        "issue": "3810",
        "page": "56-63",
    },
    {
        "DOI": "10.1177/030631293023002004",
        "type": "journal-article",
        "title": ["The Matthew Matilda Effect in Science"],
        "container-title": ["Social Studies of Science"],
        "author": [{"given": "Margaret W.", "family": "Rossiter"}],
        "issued": {"date-parts": [[1993, 5]]},
        "volume": "23",
        "issue": "2",
        "page": "325-341",
    },
]


def answer(request: httpx2.Request) -> httpx2.Response:
    """Answers instead of Crossref. Screenshots depend on no service in the internet."""
    if request.url.host == "api.crossref.org":
        return httpx2.Response(200, json={"status": "ok", "message": {"total-results": 2, "items": CROSSREF}})
    return httpx2.Response(404)


def main() -> None:
    """Prepare the data and run until the process is stopped."""
    with tempfile.TemporaryDirectory() as directory:
        settings = replace(Settings.from_environment(), data_dir=Path(directory), admin_password=PASSWORD)
        core = Core(settings, lambda router: lambda: None)
        core.database.migrate()
        user = core.access.add_user("ann", PASSWORD, "Ann Miller")
        for project, libraries in {
            "History of the book": {"books": "Print and reading", "sources": "Primary sources"},
            "Teaching": {"seminar": "Seminar reader"},
        }.items():
            added = core.access.add_project(project)
            core.access.set_member(added.id, user.id, Right.EDIT)
            for library, name in libraries.items():
                core.libraries.add(library, name)
                core.access.set_library(added.id, library)
        app = create_app(settings)
        app.state.core.web.answer_with(answer)
        uvicorn.run(app, port=int(sys.argv[1]), timeout_graceful_shutdown=1)


if __name__ == "__main__":
    os.environ.setdefault("BIBLIOGRAPH_CLIENT_DIR", "client/compiled/build")
    main()
