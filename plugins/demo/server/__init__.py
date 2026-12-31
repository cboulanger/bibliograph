"""The guided tour: gives each user an example library, and brings it back into its original state."""

import sqlite3
import threading
from typing import Annotated

from bibliograph.plugin_api import (
    Conflict,
    CurrentUser,
    File,
    LibrariesChanged,
    LibraryStore,
    Right,
    User,
    UserDeleted,
    migration,
    on,
    on_start,
    post,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field

from .examples import Example, fill, new_id, read_examples, restore

MAX_KEYS = 100


class ExampleLibraries(BaseModel):
    """The libraries of the tour, which belong to one user."""

    project: str
    library: str
    """The main one, in which the chapters take place"""
    second: str
    """A smaller one, for what concerns several libraries"""


class Keys(BaseModel):
    """Items of the main library."""

    keys: Annotated[list[str], Field(max_length=MAX_KEYS)]


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @migration(File.APP, 1)
    def create_table(self, connection: sqlite3.Connection) -> None:
        """Which libraries were created for whom."""
        connection.execute(
            "CREATE TABLE demo_libraries "
            "(user_id TEXT PRIMARY KEY, project TEXT NOT NULL, library TEXT NOT NULL, second TEXT NOT NULL)"
        )

    @on_start
    def start(self) -> None:
        """Read the examples, and delete those of users who were deleted while the plugin did not run."""
        self._main, self._second = read_examples()
        self._lock = threading.Lock()
        with self.context.database.read() as connection:
            owners = {row["user_id"] for row in connection.execute("SELECT user_id FROM demo_libraries")}
        for user_id in owners - {account.user.id for account in self.context.access.accounts()}:
            self._forget(user_id)

    @on(UserDeleted)
    def forget_user(self, event: UserDeleted) -> None:
        """Delete the example libraries of a user."""
        self._forget(event.user)

    def _forget(self, user_id: str) -> None:
        with self._lock:
            known = self._find(user_id)
            if known:
                self._delete(user_id, known)

    @post("/libraries")
    def open_libraries(self, user: CurrentUser) -> ExampleLibraries:
        """The example libraries of the user, which are created if there are none."""
        with self._lock:
            known = self._find(user.id)
            if known and self._is_complete(user, known):
                return known
            if known:
                self._delete(user.id, known)
            return self._create(user)

    @post("/libraries/reset")
    def reset_libraries(self, user: CurrentUser) -> ExampleLibraries:
        """New example libraries instead of the present ones, which are deleted with everything that the user did there."""
        with self._lock:
            known = self._find(user.id)
            if known:
                self._delete(user.id, known)
            return self._create(user)

    @post("/items/restore", status_code=204)
    def restore_items(self, change: Keys, user: CurrentUser) -> None:
        """Give some items of the main library their original content back. Everything else stays as it is."""
        with self._lock:
            known = self._find(user.id)
            if known and self._is_complete(user, known):
                content = self.context.service(LibraryStore).open(known.library, user)
                restore(content, self._main, change.keys)

    def _find(self, user_id: str) -> ExampleLibraries | None:
        with self.context.database.read() as connection:
            row = connection.execute("SELECT * FROM demo_libraries WHERE user_id = ?", (user_id,)).fetchone()
        return ExampleLibraries(project=row["project"], library=row["library"], second=row["second"]) if row else None

    def _is_complete(self, user: User, known: ExampleLibraries) -> bool:
        """Whether administrators have left the libraries as they were created."""
        rights = {library.id: library.right for library in self.context.access.libraries(user)}
        return all(rights.get(library, 0) >= Right.EDIT for library in (known.library, known.second))

    def _create(self, user: User) -> ExampleLibraries:
        access = self.context.access
        # The names of projects and libraries are unique in the installation
        project = access.add_project(
            _free_name(f"Examples ({user.username})", [each.name for each in access.projects()])
        )
        created: list[str] = []
        try:
            for example in (self._main, self._second):
                created.append(self._add_library(example, user))
                access.set_library(project.id, created[-1])
            # Managers could find out who else has an account, by adding members. In a demo, everybody can be a user
            access.set_member(project.id, user.id, Right.EDIT)
            with self.context.database.write() as connection:
                connection.execute("INSERT INTO demo_libraries VALUES (?, ?, ?, ?)", (user.id, project.id, *created))
        except BaseException:
            for library in created:
                self.context.libraries.delete(library)
            access.delete_project(project.id)
            raise
        self.context.emit(LibrariesChanged())
        return ExampleLibraries(project=project.id, library=created[0], second=created[1])

    def _add_library(self, example: Example, user: User) -> str:
        libraries = self.context.libraries
        name = _free_name(f"{example.name} ({user.username})", [each.name for each in libraries.list()])
        library = libraries.add(new_id(example.name), name).id
        try:
            fill(self.context.service(LibraryStore), library, example)
        except BaseException:
            libraries.delete(library)
            raise
        return library

    def _delete(self, user_id: str, known: ExampleLibraries) -> None:
        with self.context.database.write() as connection:
            connection.execute("DELETE FROM demo_libraries WHERE user_id = ?", (user_id,))
        present = {library.id for library in self.context.libraries.list()}
        for library in {known.library, known.second} & present:
            self.context.libraries.delete(library, forever=True)
        self.context.access.delete_project(known.project)
        self.context.emit(LibrariesChanged())


def _free_name(name: str, taken: list[str]) -> str:
    """The name, with a number if there is another one that is the same."""
    names = {each.casefold() for each in taken}
    for number in range(1, 1000):
        candidate = name if number == 1 else f"{name} {number}"
        if candidate.casefold() not in names:
            return candidate
    raise Conflict(f"There are too many called '{name}'")
