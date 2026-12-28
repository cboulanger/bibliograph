"""Starts the server for the end-to-end tests, with an empty data directory and some users.

All users have the password that `helpers.js` uses. Ann and Carl can edit "Books" and "Remote books", which belongs to the
simulated system in `tests/plugins`. Bob and Lea can see these; only one test uses Lea, because it changes the layout of
the window. Ann can also see "Old books", and the administrator can reach no library. Mia manages these two and "Restored
books", which nobody else uses: tests run at the same time, and restoring a library would remove what another test has
just added.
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
from bibliograph.testing import recorded_answers

PASSWORD = "correct horse"


def main() -> None:
    """Prepare the data and run until the process is stopped."""
    with tempfile.TemporaryDirectory() as directory:
        settings = Settings.from_environment()
        settings = replace(
            settings,
            data_dir=Path(directory),
            admin_password=PASSWORD,
            plugin_dirs=(*settings.plugin_dirs, Path(__file__).parents[1] / "plugins"),
            enabled_plugins=settings.enabled_plugins | {"simulated_remote", "simulated_extractor"},
        )
        core = Core(settings, lambda router: lambda: None)
        core.database.migrate()
        access = core.access
        access.add_user("admin", PASSWORD, "Admin", is_admin=True)
        ann = access.add_user("ann", PASSWORD, "Ann")
        bob = access.add_user("bob", PASSWORD, "Bob")
        carl = access.add_user("carl", PASSWORD, "Carl")
        mia = access.add_user("mia", PASSWORD, "Mia")
        lea = access.add_user("lea", PASSWORD, "Lea")
        project = access.add_project("Project")
        access.set_member(project.id, ann.id, Right.EDIT)
        access.set_member(project.id, carl.id, Right.EDIT)
        access.set_member(project.id, bob.id, Right.VIEW)
        access.set_member(project.id, lea.id, Right.VIEW)
        access.set_member(project.id, mia.id, Right.MANAGE)
        core.libraries.add("books", "Books")
        access.set_library(project.id, "books")
        core.libraries.add("remote", "Remote books", kind="remote")
        access.set_library(project.id, "remote")
        old_project = access.add_project("Old project")
        access.set_member(old_project.id, ann.id, Right.VIEW)
        core.libraries.add("old", "Old books")
        access.set_library(old_project.id, "old")
        own_project = access.add_project("Project of Mia")
        access.set_member(own_project.id, mia.id, Right.MANAGE)
        core.libraries.add("restored", "Restored books")
        access.set_library(own_project.id, "restored")
        app = create_app(settings)
        # No test depends on services in the internet
        app.state.core.web.answer_with(recorded_answers(settings.plugin_dirs))
        uvicorn.run(app, port=int(sys.argv[1]), timeout_graceful_shutdown=1)


if __name__ == "__main__":
    os.environ.setdefault("BIBLIOGRAPH_CLIENT_DIR", "client/compiled/build")
    main()
