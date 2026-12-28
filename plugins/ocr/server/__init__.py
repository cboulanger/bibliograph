"""Recognizes the text of attached PDFs, and stores the result in place of the old file."""

import asyncio
import shutil
import tempfile
import threading
from enum import StrEnum
from pathlib import Path, PurePath

from bibliograph.plugin_api import (
    Conflict,
    CurrentUser,
    InvalidRequest,
    JobContext,
    LibraryContent,
    LibraryStore,
    NotFound,
    Permission,
    Right,
    ServiceUnavailable,
    file_version,
    get,
    job,
    on_start,
    post,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from ocr_kit.base import OcrEngine, OcrUserError
from ocr_kit.languages import normalize_ocr_language
from ocr_kit.ocrmypdf import OcrmypdfEngine
from ocr_kit.progress import progress_reporter
from ocr_kit.text_quality import analyze_text_layer
from pydantic import BaseModel, Field, JsonValue

RECOGNIZING = "phases.recognizing"
"""End of the code of the only phase whose steps are pages"""
PDF = "application/pdf"
LETTERS_OF_A_PAGE = 100
"""Scans with less text on average have only a printed note, for example about where they come from"""


class Choice(BaseModel):
    """What the user can choose for a PDF."""

    languages: list[str]
    """Codes such as `de`"""
    selected: list[str]
    """The language of the item, or a default"""


class Wanted(BaseModel):
    """How to recognize the text."""

    languages: list[str] = Field(min_length=1, max_length=10)
    rebuild: bool = False
    """Also if the PDF has a text already"""
    keep_old: bool = False
    """Whether the old file becomes a further attachment"""


class RecognizeJob(Wanted):
    """The parameters of the job."""

    library: str
    attachment: str
    username: str


class Started(BaseModel):
    """A job that was started. Events tell about its progress."""

    job: str


class Outcome(StrEnum):
    """What has happened to the PDF."""

    REPLACED = "replaced"
    ADDED = "added"
    """Somebody else has changed the file in the meantime, so the result is a further attachment"""
    UNCHANGED = "unchanged"
    """It has a text already"""


class Text(StrEnum):
    """What text a PDF has."""

    GOOD = "good"
    NOTE = "note"
    """Only a note on scanned pages. The engine would take this for the text of the pages"""
    INCOMPLETE = "incomplete"
    """None, a damaged one, or not on all pages. The engine finds out what to do"""


class Recognized(BaseModel):
    """The result of the job."""

    outcome: Outcome
    attachment: str
    """Key of the attachment with the text"""


class Plugin(BasePlugin):
    """The server side of the plugin."""

    engine: OcrEngine

    @on_start
    def start(self) -> None:
        """Look for the programs."""
        self.engine = OcrmypdfEngine()
        self._running = threading.Lock()
        if not self.engine.is_available():
            raise ServiceUnavailable(
                "The program 'tesseract' or its languages are not installed on the server. Install them, and switch the plugin off and on again"
            )

    @get("/libraries/{library}/attachments/{key}/languages", Permission.EDIT)
    def list_languages(self, library: str, key: str, user: CurrentUser) -> Choice:
        """The languages for this PDF."""
        content = self.context.service(LibraryStore).open(library, user)
        parent = _find_parent(content, key)
        languages = self.engine.get_languages()
        stated = next((item.fields.get("language", "") for item in content.get([parent])), "")
        language = _match(stated, languages)
        return Choice(languages=languages, selected=[language] if language else self.engine.get_default_languages())

    @post("/libraries/{library}/attachments/{key}/recognitions", Permission.EDIT)
    async def recognize(self, library: str, key: str, wanted: Wanted, user: CurrentUser) -> Started:
        """Recognize the text of a PDF."""
        unknown = set(wanted.languages) - set(self.engine.get_languages())
        if unknown:
            raise InvalidRequest(f"The server cannot recognize these languages: {', '.join(sorted(unknown))}")

        def check() -> None:
            content = self.context.service(LibraryStore).open(library, user)
            _find_parent(content, key)
            if not content.can_add_files():
                raise InvalidRequest("The files of this library cannot be changed")

        await asyncio.to_thread(check)
        params = RecognizeJob(library=library, attachment=key, username=user.username, **wanted.model_dump())
        return Started(job=(await self.context.submit_job("recognize", params, user)).id)

    @job("recognize", max_concurrent=1)
    async def run(self, context: JobContext, params: RecognizeJob) -> JsonValue:
        """Recognize the text, and store the PDF. Only one job runs at a time, because it uses all processors."""
        return (await asyncio.to_thread(self._recognize, context, params)).model_dump(mode="json")

    def _open(self, params: RecognizeJob) -> LibraryContent:
        """The library, if the user may still change it."""
        user = self.context.access.find_user(params.username)
        self.context.access.require(user, params.library, Right.EDIT)
        return self.context.service(LibraryStore).open(params.library, user)

    def _recognize(self, context: JobContext, params: RecognizeJob) -> Recognized:
        def report(
            *,
            phase: str,
            done: int | None,
            total: int | None,
            unit: str | None,
            eta_seconds: int | None,
            **phase_detail: object,
        ) -> None:
            if not str(phase_detail.get("phase_code")).endswith(RECOGNIZING):
                done = total = None
            context.report_threadsafe(phase=phase, done=done, total=total)

        # The thread of a cancelled job goes on until its next report, while the next job starts
        with self._running, tempfile.TemporaryDirectory() as name:
            context.check_cancelled()
            old, new = Path(name) / "old.pdf", Path(name) / "new.pdf"
            with self._open(params).open_file(params.attachment) as file:
                file_name = file.name
                shutil.copyfile(file.path, old)
            seen = file_version(old)
            state = _examine(old)
            if state is Text.GOOD and not params.rebuild:
                return Recognized(outcome=Outcome.UNCHANGED, attachment=params.attachment)
            rebuild = params.rebuild or state is Text.NOTE
            try:
                with progress_reporter(report, context.check_cancelled):
                    self.engine.recognize(old, new, params.languages, {}, rebuild)
            except OcrUserError as error:
                raise InvalidRequest(str(error)) from error
            context.check_cancelled()

            content = self._open(params)
            parent = _find_parent(content, params.attachment)
            if params.keep_old:
                content.add_file(old, _rename(file_name, "original"), PDF, parent)
            try:
                content.replace_file(params.attachment, new, seen)
            except Conflict:
                key = content.add_file(new, _rename(file_name, "text"), PDF, parent)
                return Recognized(outcome=Outcome.ADDED, attachment=key)
            return Recognized(outcome=Outcome.REPLACED, attachment=params.attachment)


def _find_parent(content: LibraryContent, key: str) -> str:
    """The key of the item that a PDF belongs to."""
    for item in content.get([key]):
        if item.parent and item.fields.get("filename", "").lower().endswith(".pdf"):
            return item.parent
    raise NotFound("There is no such PDF")


def _examine(pdf: Path) -> Text:
    try:
        report = analyze_text_layer(pdf)
    except Exception:  # noqa: BLE001 - damaged files cause all kinds of errors, and the engine can repair some
        return Text.INCOMPLETE
    if report.status != "good" or report.image_only_pages:
        return Text.INCOMPLETE
    return Text.NOTE if report.char_count < LETTERS_OF_A_PAGE * report.pages_analyzed else Text.GOOD


def _match(text: str, languages: list[str]) -> str:
    """The language that an item states, for example as `de-CH` or `ger`, or an empty text."""
    code = normalize_ocr_language(text) or ""
    primary = code.split("-")[0]
    return next((each for each in (code, primary) if each in languages), "")


def _rename(name: str, addition: str) -> str:
    """`article.pdf` becomes `article (original).pdf`."""
    path = PurePath(name)
    return f"{path.stem} ({addition}){path.suffix}"
