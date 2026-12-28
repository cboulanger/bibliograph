"""Finds references in text and PDFs with a language model. The user decides which of them become items."""

import asyncio
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from threading import Event
from typing import Annotated

from bibliograph.plugin_api import (
    CurrentUser,
    ExtractorsChanged,
    Inference,
    InvalidRequest,
    ItemChange,
    JobContext,
    LanguageModel,
    LibraryStore,
    ModelsChanged,
    Permission,
    ReferenceExtractor,
    ReferenceExtractors,
    job,
    on,
    on_start,
    post,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from fastapi import Body
from pydantic import BaseModel, Field, JsonValue

from .extractor import MAX_TEXT, Extractor
from .pdf import parse_pages, read_pdf
from .reading import Reading, read, split
from .reading import read_pdf as ask_about_pdf

MAX_PDF = 50_000_000
"""Bytes"""
MAX_WAITING = 20
"""Texts whose job has not started"""


class Text(BaseModel):
    """A text with references."""

    text: str = Field(max_length=MAX_TEXT, repr=False)


class ReadJob(BaseModel):
    """The parameters of the job. The text is not among them, because the job queue would store it."""

    content: str


class Started(BaseModel):
    """A job that was started. Events tell about its progress."""

    job: str
    model: str
    """Name of the language model"""


class References(BaseModel):
    """The result of the job."""

    items: list[ItemChange]
    """In the order of the text. Nothing is stored"""
    problems: list[str]


@dataclass(frozen=True)
class Waiting:
    """What a job shall read."""

    model: LanguageModel
    types: list[str]
    text: str = ""
    pdf: bytes = b""
    pages: tuple[int, int] | None = None


class Plugin(BasePlugin, ReferenceExtractors):
    """The server side of the plugin."""

    @on_start
    def start(self) -> None:
        """Prepare the memory for what jobs shall read."""
        self._waiting: dict[str, Waiting] = {}

    @provides(ReferenceExtractors)
    def service(self) -> ReferenceExtractors:
        """The plugin `reference_extraction` asks for it."""
        return self

    def extractors(self) -> Sequence[ReferenceExtractor]:
        """One service, for all models."""
        return (Extractor(self.context.service(Inference)),)

    @on(ModelsChanged)
    def notice_models(self, event: ModelsChanged) -> None:
        """The service can be offered for other libraries now."""
        self.context.emit(ExtractorsChanged())

    def _prepare(self, library: str, user: CurrentUser) -> tuple[LanguageModel, list[str]]:
        model = self.context.service(Inference).model(user, library, "text_import")
        return model, list(self.context.service(LibraryStore).open(library, user).schema.types)

    async def _start(self, waiting: Waiting, user: CurrentUser) -> Started:
        content = uuid.uuid4().hex
        while len(self._waiting) >= MAX_WAITING:
            self._waiting.pop(next(iter(self._waiting)))
        self._waiting[content] = waiting
        started = await self.context.submit_job("read", ReadJob(content=content), user)
        return Started(job=started.id, model=waiting.model.label)

    @post("/libraries/{library}/texts", Permission.EDIT)
    async def read_text(self, library: str, text: Text, user: CurrentUser) -> Started:
        """Find references in a text."""
        if not text.text.strip():
            raise InvalidRequest("Please enter a text")
        model, types = await asyncio.to_thread(self._prepare, library, user)
        return await self._start(Waiting(model, types, text=text.text), user)

    @post("/libraries/{library}/pdfs", Permission.EDIT)
    async def read_file(
        self,
        library: str,
        content: Annotated[bytes, Body(media_type="application/pdf")],
        user: CurrentUser,
        pages: str = "",
    ) -> Started:
        """Find references in a PDF.

        Args:
            library: Where the references shall go
            content: The file
            user: The user
            pages: For example "12-15". Empty: all
        """
        if len(content) > MAX_PDF:
            raise InvalidRequest("The PDF is too large")
        wanted = parse_pages(pages)
        model, types = await asyncio.to_thread(self._prepare, library, user)
        return await self._start(Waiting(model, types, pdf=content, pages=wanted), user)

    @job("read", max_concurrent=4)
    async def read(self, context: JobContext, params: ReadJob) -> JsonValue:
        """Ask the model about each part."""
        waiting = self._waiting.pop(params.content, None)
        if waiting is None:
            raise InvalidRequest("The server was restarted. Please try again")
        stopped = Event()
        try:
            found = await asyncio.to_thread(self._read, context, waiting, stopped)
        finally:
            # A thread cannot be cancelled, but it can stop before the next request
            stopped.set()
        return References(items=found.items, problems=found.problems).model_dump(mode="json")

    def _read(self, context: JobContext, waiting: Waiting, stopped: Event) -> Reading:
        text = waiting.text
        if waiting.pdf:
            text, scan = read_pdf(waiting.pdf, waiting.pages)
            if not text:
                if not waiting.model.reads_pdf:
                    raise InvalidRequest(
                        f"The PDF contains images instead of text, which the model {waiting.model.label} cannot read"
                    )
                return ask_about_pdf(waiting.model, scan, waiting.types)
            if len(text) > MAX_TEXT:
                raise InvalidRequest("The PDF is too long. Please enter the pages with the references")
        parts = list(split(text))

        def progress(done: int) -> None:
            context.report_threadsafe(done=done, total=len(parts))

        return read(waiting.model, parts, waiting.types, progress, stopped)
