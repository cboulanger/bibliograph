"""Translates questions into queries for the knowledge graph with a language model. The client runs them."""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from bibliograph.plugin_api import (
    CurrentUser,
    Inference,
    InvalidRequest,
    JobContext,
    LanguageModel,
    Permission,
    Vocabularies,
    job,
    on_start,
    post,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field, JsonValue

from .translating import task, translate

MAX_WAITING = 50
"""Questions whose job has not started"""


class Question(BaseModel):
    """A question in the words of the user."""

    text: str = Field(max_length=2000, repr=False)
    query: str = Field(default="", max_length=20_000, repr=False)
    """The first translation, if it has failed"""
    problem: str = Field(default="", max_length=5000, repr=False)
    """Why it has failed"""


class TranslateJob(BaseModel):
    """The parameters of the job. The question is not among them, because the job queue would store it."""

    question: str


class Started(BaseModel):
    """A job that was started."""

    job: str
    model: str
    """Name of the language model"""


class Translation(BaseModel):
    """The result of the job."""

    query: str
    remark: str
    """How the model has understood the question"""


@dataclass(frozen=True)
class Waiting:
    """What a job shall translate."""

    model: LanguageModel
    question: Question


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @on_start
    def start(self) -> None:
        """Prepare the memory for the questions."""
        self._waiting: dict[str, Waiting] = {}

    @post("/libraries/{library}/questions", Permission.VIEW)
    async def ask(self, library: str, question: Question, user: CurrentUser) -> Started:
        """Translate a question. Only the question goes to the model, nothing from the library."""
        if not question.text.strip():
            raise InvalidRequest("Please enter a question")
        model = await asyncio.to_thread(self.context.service(Inference).model, user, library, self.context.plugin_id)
        number = uuid.uuid4().hex
        while len(self._waiting) >= MAX_WAITING:
            self._waiting.pop(next(iter(self._waiting)))
        self._waiting[number] = Waiting(model, question)
        started = await self.context.submit_job("translate", TranslateJob(question=number), user)
        return Started(job=started.id, model=model.label)

    @job("translate", max_concurrent=4)
    async def ask_model(self, context: JobContext, params: TranslateJob) -> JsonValue:
        """Ask the model."""
        waiting = self._waiting.pop(params.question, None)
        if waiting is None:
            raise InvalidRequest("The server was restarted. Please try again")
        question = waiting.question
        vocabularies = [each for plugin in self.context.services(Vocabularies) for each in plugin.vocabularies()]
        query, remark = await asyncio.to_thread(
            translate,
            waiting.model,
            vocabularies,
            datetime.now(UTC).date(),
            task(question.text, question.query, question.problem),
        )
        return Translation(query=query, remark=remark).model_dump(mode="json")
