"""The parts of the core, connected with each other."""

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import APIRouter, Request, Response
from fastapi_jobqueue import Principal

from bibliograph.access import VISITOR, Access, GuestLogin, LoginProvider, PublicAccess, User
from bibliograph.config import Settings
from bibliograph.core_settings import CoreSettings
from bibliograph.database import Database
from bibliograph.documentation import Documentation
from bibliograph.errors import Forbidden, NotLoggedIn
from bibliograph.events import Events, UserDeleted
from bibliograph.external_login import ExternalLogin, ExternalLogins
from bibliograph.jobs import Jobs
from bibliograph.libraries import Libraries, LibraryDeleted
from bibliograph.plugin_settings import PluginSettings
from bibliograph.runtime.annotations import File, Permission
from bibliograph.runtime.manager import PluginManager
from bibliograph.runtime.services import Services
from bibliograph.schema import APP_MIGRATIONS, CORE
from bibliograph.secret_store import SecretStore
from bibliograph.settings_store import SettingsStore
from bibliograph.web import WebClient

logger = logging.getLogger(__name__)

SESSION_COOKIE = "bibliograph_session"


class Core:
    """The application without its routes."""

    def __init__(self, settings: Settings, mount: Callable[[APIRouter], Callable[[], None]]):
        """
        Args:
            settings: The settings from the environment
            mount: Adds routes to the application and returns a function that removes them
        """
        self.settings = settings
        self.database = Database(
            settings.data_dir / "app.db", lambda: [*APP_MIGRATIONS, *self.plugins.migrations(File.APP)]
        )
        store = SettingsStore(self.database, CORE)
        self.services = Services(store)
        self.own_settings = CoreSettings(store)
        self.services.add(PluginSettings, CORE, self.own_settings)
        self.access = Access(
            self.database,
            lambda: self.services.all(LoginProvider),
            self.own_settings.login_rules,
            lambda: self.services.all(GuestLogin),
            self._user_deleted,
            lambda: self.services.all(PublicAccess),
            self.own_settings.new_users_create,
        )
        self.external_logins = ExternalLogins(
            self.access, lambda: self.services.all(ExternalLogin), self.set_session_cookie, settings.secure_cookies
        )
        self.libraries = Libraries(
            self.database,
            settings.data_dir / "libraries",
            lambda: self.plugins.migrations(File.LIBRARY),
            self._library_deleted,
        )
        self.secrets = SecretStore(self.database, settings.data_dir, settings.secrets_key, settings.secrets_key_file)
        self.events = Events(self.access)
        self.jobs = Jobs(settings.data_dir / "jobs.db", self.events, self.job_principal)
        self.web = WebClient()
        self.plugins = PluginManager(self, mount)
        self.documentation = Documentation(settings, lambda: list(self.plugins.entries.values()))

    @asynccontextmanager
    async def run(self) -> AsyncIterator[None]:
        """Start everything, and stop it at the end."""
        self.database.migrate()
        self._create_first_user()
        self.events.start()
        await self.plugins.update()
        await self.jobs.start()
        try:
            yield
        finally:
            await self.jobs.stop()
            await self.plugins.stop()
            self.libraries.close(idle_for=0)
            self.database.close()
            self.web.close()

    # Dependencies of routes

    def session_user(self, request: Request) -> User | None:
        """The user of the session in the cookie, or None. If this extends the session, the answer renews the cookie."""
        token = request.cookies.get(SESSION_COOKIE)
        if not token:
            return None

        def extended() -> None:
            request.state.extended_session = token

        return self.access.session_user(token, extended=extended)

    def still_logged_in(self, request: Request) -> User | None:
        """Like `session_user`, for answers that have begun already. It does not extend the session."""
        token = request.cookies.get(SESSION_COOKIE)
        return self.access.session_user(token) if token else None

    def set_session_cookie(self, response: Response, token: str) -> None:
        """Let the browser keep the session as long as the server does."""
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=int(self.own_settings.login_rules().session_lifetime),
            httponly=True,
            samesite="strict",
            secure=self.settings.secure_cookies,
        )

    def visitor(self, request: Request, plugin_id: str = "") -> User:
        """`VISITOR`, for a request without a session, or an error if visitors may not send it.

        Args:
            request: The request, which counts for the limits
            plugin_id: The plugin that answers. Empty: the core
        """
        public = self.access.public_access()
        # A cookie without a session: the user was logged in and has to know that this is over
        if public is None or SESSION_COOKIE in request.cookies or not public.libraries():
            raise NotLoggedIn
        if plugin_id and plugin_id not in self.visitor_plugins():
            raise NotLoggedIn
        public.count(client_of(request), is_work=request.method not in ("GET", "HEAD"))
        request.state.is_visitor = True
        return VISITOR

    def visitor_plugins(self) -> list[str]:
        """The IDs of the running plugins that work for visitors, those that others need first."""
        public = self.access.public_access()
        return [entry.id for entry in self.plugins.for_visitors(public.plugins())] if public else []

    def permission(self, permission: Permission, plugin_id: str = "") -> Callable[[Request], None]:
        """A dependency that lets only those requests pass that have the permission.

        Args:
            permission: What is needed
            plugin_id: The plugin with the route
        """

        def check(request: Request) -> None:
            if permission is Permission.PUBLIC:
                return
            user = self.session_user(request)
            if user is None and permission is Permission.VISIT:
                user = self.visitor(request, plugin_id)
            if user is None:
                raise NotLoggedIn
            if permission is Permission.ADMIN and not user.is_admin:
                raise Forbidden("Only administrators can do this")
            if permission.library_right is not None and "library" in request.path_params:
                self.access.require(user, request.path_params["library"], permission.library_right)

        return check

    def job_principal(self, request: Request) -> Principal:
        """The user of a request, for the job queue."""
        user = self.session_user(request)
        if user is None:
            raise NotLoggedIn
        return Principal(id=user.id, is_admin=user.is_admin)

    def _library_deleted(self, library_id: str, forever: bool) -> None:
        self.secrets.forget_library(library_id)
        self.events.emit(LibraryDeleted(library=library_id, forever=forever))

    def _user_deleted(self, user: User) -> None:
        self.secrets.delete_all(user)
        self.events.emit(UserDeleted(user=user.id))

    def _create_first_user(self) -> None:
        if self.access.users():
            return
        if self.settings.admin_password:
            self.access.add_user("admin", self.settings.admin_password, "Administrator", is_admin=True)
            logger.info("Created the user 'admin'")
        else:
            logger.warning(
                "There are no users. Create one with 'python -m bibliograph add-user --admin <name>', or set BIBLIOGRAPH_ADMIN_PASSWORD"
            )


def client_of(request: Request) -> str:
    """The address from which a request comes."""
    return request.client.host if request.client else ""


def current_user(request: Request) -> User:
    """FastAPI dependency: the user of the request. On routes with the permission `VISIT`, this can be `VISITOR`."""
    if getattr(request.state, "is_visitor", False):
        return VISITOR
    core: Core = request.app.state.core
    user = core.session_user(request)
    if user is None:
        raise NotLoggedIn
    return user
