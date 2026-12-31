"""Creates the FastAPI application from the core, the plugins and the compiled client."""

import sys
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from os import PathLike, stat_result

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from bibliograph.access import GuestLogin
from bibliograph.config import Settings
from bibliograph.core import Core
from bibliograph.errors import BibliographError, Forbidden, NotFound
from bibliograph.routes import core_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create the application.

    Args:
        settings: Where files are; by default from the environment. If there is no compiled client, only the API is
            available
    """
    settings = settings or Settings.from_environment()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with core.run():
            yield

    app = FastAPI(
        title="Bibliograph",
        lifespan=lifespan,
        openapi_url="/api/v1/openapi.json",
        generate_unique_id_function=_operation_id,
    )

    def mount(router: APIRouter) -> Callable[[], None]:
        """Add routes before all others, because the last ones answer every path."""
        before = list(app.router.routes)
        app.include_router(router)
        added = [route for route in app.router.routes if route not in before]
        app.router.routes[:] = added + before
        app.openapi_schema = None

        def unmount() -> None:
            app.router.routes[:] = [route for route in app.router.routes if route not in added]
            app.openapi_schema = None

        return unmount

    core = app.state.core = Core(settings, mount)
    app.add_exception_handler(BibliographError, _error_response)
    app.add_middleware(GuestUploads, core=core)
    app.add_middleware(SameSiteOnly)
    app.add_middleware(SessionCookie, core=core)
    app.include_router(core_router(core))
    app.include_router(core.jobs.manager.router(tags=["core"]), prefix="/api/v1/jobs")

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def unknown(path: str) -> None:
        raise NotFound(f"There is nothing at /api/{path}")

    if settings.client_dir.is_dir():
        app.mount("/", ClientFiles(directory=settings.client_dir, html=True), name="client")
    return app


def _operation_id(route: APIRoute) -> str:
    return f"core.{route.name}"


def _error_response(_: Request, error: Exception) -> Response:
    assert isinstance(error, BibliographError)
    content = {**error.details, "code": error.code, "message": error.message}
    return JSONResponse(content, status_code=error.status_code)


class ClientFiles(StaticFiles):
    """The compiled client. Browsers ask each time whether a file has changed, so that no old client runs after an update."""

    def file_response(
        self, full_path: str | PathLike[str], stat_result: stat_result, scope: Scope, status_code: int = 200
    ) -> Response:
        """Answer with a file, or with 304 if the browser has it already."""
        response = super().file_response(full_path, stat_result, scope, status_code)
        # Without this header, browsers guess how long they can use a file without asking
        response.headers["Cache-Control"] = "no-cache"
        return response


class SessionCookie:
    """Renews the cookie of a session that the request has extended."""

    def __init__(self, app: ASGIApp, core: Core):
        self.app = app
        self.core = core

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        state = scope.setdefault("state", {})

        async def send_with_cookie(message: Message) -> None:
            token = state.get("extended_session")
            if message["type"] == "http.response.start" and token:
                carrier = Response()
                self.core.set_session_cookie(carrier, token)
                MutableHeaders(scope=message).append("set-cookie", carrier.headers["set-cookie"])
            await send(message)

        await self.app(scope, receive, send_with_cookie)


class GuestUploads:
    """Limits what guests send, for all routes at once, before anything of it is read."""

    def __init__(self, app: ASGIApp, core: Core):
        self.app = app
        self.core = core

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and self.core.services.all(GuestLogin):
            try:
                await run_in_threadpool(self._check, Request(scope))
            except BibliographError as error:
                await _error_response(Request(scope), error)(scope, receive, send)
                return
        await self.app(scope, receive, send)

    def _check(self, request: Request) -> None:
        length = request.headers.get("content-length", "0")
        # Browsers always tell the length, and the server cuts off what is longer
        is_unknown = "transfer-encoding" in request.headers
        if length == "0" and not is_unknown:
            return
        user = self.core.still_logged_in(request)
        if user is not None:
            size = sys.maxsize if is_unknown or not length.isdecimal() else int(length)
            self.core.access.count_upload(user, size)


class SameSiteOnly:
    """Refuses changes that another web site, or another application on the same domain, starts in the user's browser."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in ("GET", "HEAD", "OPTIONS"):
            # Browsers set this header, and pages cannot change it. Other clients do not send it
            origin = Headers(scope=scope).get("sec-fetch-site", "none")
            if origin not in ("same-origin", "none"):
                response = _error_response(Request(scope), Forbidden("Requests from other sites are not allowed"))
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
