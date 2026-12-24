"""Long-running work, on top of fastapi-jobqueue."""

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from fastapi_jobqueue import Job, JobAuth, JobContext, JobEvent, JobManager, Principal, SqliteJobStore
from pydantic import BaseModel, Field, JsonValue

from bibliograph.access import Access, User
from bibliograph.events import ClientEvent, Events

JobHandler = Callable[..., Awaitable[JsonValue]]
"""Receives the `JobContext`, and the parameters if the job has any"""


class JobChanged(ClientEvent, name="core.job_changed"):
    """A job was submitted, reports progress or has ended. Sent to the user who started it."""

    owner: str = Field(exclude=True)
    job: JobEvent

    def visible_to(self, user: User, access: Access) -> bool:
        return user.id == self.owner


class Jobs:
    """Registers and starts jobs. The plugin that starts a job has checked the rights of the user before."""

    def __init__(self, path: Path, events: Events, current_principal: Callable[..., Principal]):
        """
        Args:
            path: File of the job queue
            events: Receives a `JobChanged` for every change
            current_principal: FastAPI dependency that returns the user of a request
        """
        self.manager = JobManager(
            SqliteJobStore(path), auth=JobAuth(current_principal=current_principal), structured_errors=True
        )
        self._events = events
        self._stopped = False

    async def start(self) -> None:
        """Start working on the queue. Call it when all plugins have registered their jobs."""
        await self.manager.start()
        self.manager.events.subscribe(self._forward)

    async def stop(self) -> None:
        """Stop working. Resumable jobs continue after the next start."""
        self._stopped = True
        await self.manager.stop()

    def register(
        self,
        name: str,
        handler: JobHandler,
        params: type[BaseModel] | None,
        max_concurrent: int | None,
        resumable: bool,
    ) -> None:
        """Add a type of job. Browsers cannot submit it directly, because the queue cannot check rights to libraries."""

        async def run(context: JobContext, values: Any) -> JsonValue:
            return await (handler(context, values) if params else handler(context))

        self.manager.handler(
            name,
            params_model=params,
            max_concurrent=max_concurrent,
            resumable=resumable,
            cancel_task=True,
            rest=False,
        )(run)

    async def unregister(self, name: str) -> None:
        """Remove a type of job and cancel its unfinished jobs, unless the application ends."""
        if not self._stopped:
            await self.manager.cancel_all(job_type=name)
        self.manager.types.pop(name, None)

    async def submit(self, name: str, params: BaseModel | None, user: User) -> Job:
        """Start a job on behalf of a user."""
        return await self.manager.submit(name, params.model_dump(mode="json") if params else None, owner=user.id)

    def _forward(self, event: JobEvent, owner: str, visibility: str) -> bool:
        # The job queue calls this filter for every event. Passing the event on here saves a second queue
        self._events.emit(JobChanged(owner=owner, job=event))
        return False
