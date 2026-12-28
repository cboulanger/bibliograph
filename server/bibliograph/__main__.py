"""Commands for administrators: `python -m bibliograph --help`.

They create the first administrator and what scripts need, and make backups. All but `restore` can run while the server is running.
"""

import argparse
import getpass
import sys

from bibliograph.access import Right
from bibliograph.config import Settings
from bibliograph.copying import read_archive, write_archive
from bibliograph.core import Core
from bibliograph.errors import BibliographError, InvalidRequest
from bibliograph.libraries import LOCAL


def main(arguments: list[str] | None = None) -> int:
    """Run a command and return the exit code."""
    parser = argparse.ArgumentParser(prog="python -m bibliograph", description="Administration of Bibliograph")
    commands = parser.add_subparsers(dest="command", required=True)

    add_user = commands.add_parser("add-user", help="create a user; asks for the password")
    add_user.add_argument("username")
    add_user.add_argument("--name", default="", help="full name")
    add_user.add_argument("--admin", action="store_true", help="make the user an administrator")

    set_password = commands.add_parser("set-password", help="change the password of a user")
    set_password.add_argument("username")

    add_project = commands.add_parser("add-project", help="create a project")
    add_project.add_argument("project")

    add_member = commands.add_parser("add-member", help="add a user to a project, or change the role")
    add_member.add_argument("project")
    add_member.add_argument("username")
    add_member.add_argument("--role", choices=["viewer", "editor", "manager"], default="viewer")

    add_library = commands.add_parser("add-library", help="create a library in a project")
    add_library.add_argument("project")
    add_library.add_argument("id", help="lower-case letters, digits, '-' and '_'; cannot be changed")
    add_library.add_argument("--name", default="", help="name for the users")
    add_library.add_argument("--kind", default=LOCAL, help="provider of the content; cannot be changed")

    commands.add_parser("backup", help="write all data as a tar archive to the standard output")
    commands.add_parser("restore", help="read such an archive into an empty data directory, while the server is off")

    options = parser.parse_args(arguments)
    if options.command in ("backup", "restore"):
        return _copy_data(options.command)
    core = Core(Settings.from_environment(), lambda router: lambda: None)
    core.database.migrate()
    access = core.access
    try:
        match options.command:
            case "add-user":
                access.add_user(options.username, _ask_password(), options.name, is_admin=options.admin)
            case "set-password":
                access.set_password(access.find_user(options.username).id, _ask_password())
            case "add-project":
                access.add_project(options.project)
            case "add-member":
                role = {"viewer": Right.VIEW, "editor": Right.EDIT, "manager": Right.MANAGE}[options.role]
                user = access.find_user(options.username)
                access.set_member(access.find_project(options.project).id, user.id, role)
            case "add-library":
                project = access.find_project(options.project)
                library = core.libraries.add(options.id, options.name, options.kind)
                access.set_library(project.id, library.id)
    except BibliographError as error:
        print(error.message, file=sys.stderr)
        return 1
    return 0


def _copy_data(command: str) -> int:
    """Write or read an archive. This needs no database, and a restored one has to be there first."""
    data_dir = Settings.from_environment().data_dir
    try:
        if command == "restore":
            read_archive(sys.stdin.buffer, data_dir)
        elif sys.stdout.isatty():
            raise InvalidRequest("Write the archive to a file: python -m bibliograph backup > backup.tar")
        else:
            write_archive(data_dir, sys.stdout.buffer)
    except BibliographError as error:
        print(error.message, file=sys.stderr)
        return 1
    return 0


def _ask_password() -> str:
    """Ask in the terminal, or read one line if the input comes from somewhere else."""
    return getpass.getpass("Password: ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n")


if __name__ == "__main__":
    sys.exit(main())
