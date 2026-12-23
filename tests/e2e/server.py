"""Starts the server for the end-to-end tests, with an empty data directory and some users.

All users have the password that `helpers.js` uses. Ann can edit the library "Books" and see "Old books", Bob can see
"Books", and the administrator can reach no library.
"""

import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

import uvicorn
from bibliograph.access import Right
from bibliograph.app import create_app
from bibliograph.config import Settings
from bibliograph.core import Core

PASSWORD = "correct horse"


def main() -> None:
    """Prepare the data and run until the process is stopped."""
    with tempfile.TemporaryDirectory() as directory:
        settings = replace(Settings.from_environment(), data_dir=Path(directory), admin_password=PASSWORD)
        core = Core(settings, lambda router: lambda: None)
        core.database.migrate()
        access = core.access
        access.add_user("admin", PASSWORD, "Admin", is_admin=True)
        ann = access.add_user("ann", PASSWORD, "Ann")
        bob = access.add_user("bob", PASSWORD, "Bob")
        project = access.add_project("Project")
        access.set_member(project.id, ann.id, Right.EDIT)
        access.set_member(project.id, bob.id, Right.VIEW)
        core.libraries.add("books", "Books")
        access.set_library(project.id, "books")
        old_project = access.add_project("Old project")
        access.set_member(old_project.id, ann.id, Right.VIEW)
        core.libraries.add("old", "Old books")
        access.set_library(old_project.id, "old")
        uvicorn.run(create_app(settings), port=int(sys.argv[1]), timeout_graceful_shutdown=1)


if __name__ == "__main__":
    os.environ.setdefault("BIBLIOGRAPH_CLIENT_DIR", "client/compiled/build")
    main()
