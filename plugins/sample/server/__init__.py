"""Sample plugin: short notes for each library.

It uses every annotation once. The directory can be deleted without any other change.
"""

import asyncio
import hashlib
import sqlite3

from bibliograph.plugin_api import (
    CurrentUser,
    File,
    InvalidRequest,
    Job,
    JobContext,
    LibraryEvent,
    Permission,
    PluginSettings,
    SecretService,
    SettingField,
    get,
    job,
    migration,
    on,
    on_start,
    post,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field


class NoteAdded(LibraryEvent, name="sample.note_added"):
    """Somebody has added a note."""

    text: str


class NewNote(BaseModel):
    """A note to add."""

    text: str = Field(min_length=1, max_length=1000)


class Note(NewNote):
    """A stored note."""

    id: int
    author: str


class CountParameters(BaseModel):
    """What the job works on."""

    library: str


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @migration(File.LIBRARY, 1)
    def create_tables(self, connection: sqlite3.Connection) -> None:
        """Tables of plugins start with the plugin's ID."""
        connection.execute(
            "CREATE TABLE sample_notes (id INTEGER PRIMARY KEY, author TEXT NOT NULL, text TEXT NOT NULL)"
        )

    @on_start
    def start(self) -> None:
        """Announce the service that needs a secret."""
        self.added = 0
        self.context.secrets.register(
            SecretService(
                "signature",
                {"en": "Signature key", "de": "Schlüssel für Unterschriften"},
                description={
                    "en": "Signs notes. Any text will do.",
                    "de": "Unterschreibt Notizen. Jeder Text ist möglich.",
                },
            )
        )

    @provides(PluginSettings)
    def plugin_settings(self) -> PluginSettings:
        """Administrators find these settings in the menu "Admin", "Plugins"."""
        self._settings = PluginSettings(
            self.context.plugin_id,
            self.context.settings,
            [
                SettingField(
                    id="longest_note",
                    labels={"en": "Longest note", "de": "Längste Notiz"},
                    kind="number",
                    default=1000,
                    minimum=1,
                    help={"en": "Number of letters", "de": "Anzahl der Zeichen"},
                )
            ],
        )
        return self._settings

    @get("/libraries/{library}/notes", Permission.VIEW)
    def list_notes(self, library: str) -> list[Note]:
        """All notes of a library."""
        with self.context.libraries.open(library).read() as connection:
            rows = connection.execute("SELECT id, author, text FROM sample_notes ORDER BY id").fetchall()
        return [Note(id=row["id"], author=row["author"], text=row["text"]) for row in rows]

    @post("/libraries/{library}/notes", Permission.EDIT, status_code=201)
    def add_note(self, library: str, note: NewNote, user: CurrentUser) -> Note:
        """Add a note."""
        if len(note.text) > self._settings.number("longest_note"):
            raise InvalidRequest("The note is too long")
        with self.context.libraries.open(library).write() as connection:
            cursor = connection.execute("INSERT INTO sample_notes (author, text) VALUES (?, ?)", (user.name, note.text))
        self.context.emit(NoteAdded(library=library, text=note.text))
        return Note(id=cursor.lastrowid or 0, author=user.name, text=note.text)

    @on(NoteAdded)
    async def count_added(self, event: NoteAdded) -> None:
        """Handlers run after the request has been answered."""
        self.added += 1
        self.context.logger.info("Note %d added to '%s'", self.added, event.library)

    @get("/signature")
    def sign(self, text: str, user: CurrentUser) -> str:
        """Sign a text with the user's secret. If it is missing, the client asks for it and repeats the request."""
        key = self.context.secrets.get("signature", user)
        return hashlib.blake2b(text.encode(), key=hashlib.sha256(key.encode()).digest()).hexdigest()[:16]

    @post("/libraries/{library}/count", Permission.VIEW, status_code=202)
    async def start_count(self, library: str, user: CurrentUser) -> Job:
        """Count the letters in all notes, as a job."""
        return await self.context.submit_job("count", CountParameters(library=library), user)

    @job("count", max_concurrent=1)
    async def count_letters(self, job: JobContext, parameters: CountParameters) -> dict[str, int]:
        """The work of the job. The rights of the user were checked when it was submitted."""
        notes = await asyncio.to_thread(self.list_notes, parameters.library)
        letters = 0
        for number, note in enumerate(notes, 1):
            letters += len(note.text)
            await job.report(done=number, total=len(notes), unit="notes")
        return {"letters": letters}
