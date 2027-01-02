"""Routes of the core below `/api/v1`. The operation IDs are `core.<function>`; the client calls routes by them."""

from collections.abc import Collection
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from bibliograph.access import Access, User
from bibliograph.core import SESSION_COOKIE, Core, client_of, current_user
from bibliograph.errors import BibliographError, NotFound
from bibliograph.events import ClientEvent, SecretChanged, UserRegistered
from bibliograph.readme import readme_html
from bibliograph.runtime.annotations import Permission
from bibliograph.runtime.manager import Entry, Status
from bibliograph.runtime.manifest import README, Category, Dependencies
from bibliograph.runtime.packages import PythonPackage
from bibliograph.secret_store import SecretScope


class Health(BaseModel):
    """Answer of the health check."""

    status: str


class Credentials(BaseModel):
    """What the user enters to log in."""

    username: str = Field(max_length=200)
    password: str = Field(max_length=1000)
    connect: bool = False
    """Whether to connect the account with the one at the other site from which the user has just come"""


class LoginWay(BaseModel):
    """Another web site at which users can log in."""

    id: str
    name: str


class LoginStart(BaseModel):
    """What the browser needs to remember while the user is at the other site."""

    back: str = Field(default="", max_length=4000)
    """The part of the address after the `#`, with this character"""


class LoginPage(BaseModel):
    """The page of the other site."""

    address: str


class ArrivalInfo(BaseModel):
    """Somebody has come back from another site without a session."""

    site: str
    """Name of the site"""
    username: str
    """The name there"""
    problem: str
    """Why the login has failed. Empty: the account there is not connected with one here yet"""
    new_users: Literal["refused", "after_approval", "at_once"]
    """Whether the user can create an account"""
    is_waiting: bool
    """The user has created an account, which an administrator has to approve first"""


class NewAccount(BaseModel):
    """What somebody who comes from another site enters to create an account."""

    username: str = Field(max_length=200)
    name: str = Field(default="", max_length=200)
    email: str = Field(default="", max_length=200)


class UserInfo(BaseModel):
    """The user of the session."""

    id: str
    username: str
    name: str
    is_admin: bool
    may_create: bool
    """Whether the user may create libraries"""


class OwnerInfo(BaseModel):
    """To whom a library belongs."""

    username: str
    name: str


class LibraryInfo(BaseModel):
    """A library that the user can reach."""

    id: str
    name: str
    right: Literal["visit", "view", "edit", "manage"]
    """`visit`: the user is no member, but everybody can read the library"""
    owner: OwnerInfo | None = None
    """Null if there is none, or if the user is no member"""
    is_shared: bool = False
    """Whether it is shared with single users"""


class ProjectInfo(BaseModel):
    """A project of the user."""

    id: str
    name: str
    libraries: list[str]
    """IDs of its libraries, sorted by name"""


class PublicInfo(BaseModel):
    """What everybody can read without an account."""

    title: str
    text: str
    """Plain text"""
    imprint: str
    privacy: str
    """Addresses of pages, or empty"""
    offers_login: bool
    """Whether to show visitors where to log in"""
    libraries: list[LibraryInfo]
    """Those that do not belong to the user anyway"""
    plugins: list[str]
    """IDs of the plugins that work for these libraries"""


class Session(BaseModel):
    """What the client needs to know after login."""

    user: UserInfo | None
    login_message: str
    """Plain text of the administrators for the login page. Everybody can read it"""
    guest_notice: dict[str, str] | None = None
    """Before login: what visitors without an account should know, by language. Null if they cannot come in"""
    login_ways: list[LoginWay] = []
    """Before login: other sites at which users can log in"""
    arrival: ArrivalInfo | None = None
    """Before login: what has become of a login at another site"""
    libraries: list[LibraryInfo] = []
    projects: list[ProjectInfo] = []
    public: PublicInfo | None = None
    """Null if there is nothing without an account"""


class ActiveExtension(BaseModel):
    """A client extension of a running plugin."""

    url: str
    needs: list[str]
    """Other plugins that this extension uses. All of them are running"""


class ActivePlugin(BaseModel):
    """A running plugin, for the client to start its counterpart."""

    id: str
    requires: list[str]
    late: list[str]
    optional: list[str]
    extensions: list[ActiveExtension]


class PluginInfo(BaseModel):
    """An installed plugin, for administrators."""

    id: str
    name: str
    version: str
    description: str
    category: Category
    repository: str
    """Address of the source code, or empty"""
    needs: list[str]
    """IDs of the plugins without which it does not run. They may not be installed"""
    optional: list[str]
    """IDs of the plugins that it uses if they run"""
    python_packages: list[PythonPackage]
    node_packages: dict[str, str]
    """npm packages in the client, with their versions"""
    has_readme: bool
    required: bool
    """Whether it cannot be switched off"""
    enabled: bool
    status: Status
    error: str


class PluginSwitch(BaseModel):
    """Whether a plugin is switched on."""

    enabled: bool
    with_needed: bool = False
    """Whether to switch on the plugins that it needs too"""


class Readme(BaseModel):
    """What a plugin does."""

    html: str
    """Without scripts, and without anything that the browser would load"""


class SecretInfo(BaseModel):
    """A service that needs a secret. The value is never part of an answer."""

    id: str
    labels: dict[str, str]
    scope: SecretScope
    description: dict[str, str]
    help_url: str
    stored: bool
    used_by: list[str]
    """What stops working without the secret of the user, for example names of libraries"""


class SecretValue(BaseModel):
    """A new secret."""

    value: str = Field(max_length=10_000, repr=False)


class SecretsDeleted(BaseModel):
    """How many secrets were deleted."""

    deleted: int


class PluginsChanged(ClientEvent, name="core.plugins_changed"):
    """Plugins were started or stopped."""

    def visible_to(self, user: User, access: Access) -> bool:
        return True


SessionUser = Annotated[User, Depends(current_user)]


def core_router(core: Core) -> APIRouter:
    """The routes of the core."""
    router = APIRouter(prefix="/api/v1", tags=["core"])
    admin = [Depends(core.permission(Permission.ADMIN))]

    def public_info(own: Collection[str]) -> PublicInfo | None:
        """What is public, without the libraries of the user."""
        public = core.access.public_access()
        libraries = core.access.public_libraries()
        if public is None or not libraries:
            return None
        page = public.page()
        return PublicInfo(
            title=page.title,
            text=page.text,
            imprint=page.imprint,
            privacy=page.privacy,
            offers_login=page.offers_login,
            libraries=[
                LibraryInfo(id=library.id, name=library.name, right="visit")
                for library in libraries
                if library.id not in own
            ],
            plugins=core.visitor_plugins(),
        )

    def user_or_visitor(request: Request) -> User:
        return core.session_user(request) or core.visitor(request)

    Reader = Annotated[User, Depends(user_or_visitor)]

    def arrival_info(request: Request) -> ArrivalInfo | None:
        arrival = core.external_logins.arrival(request)
        if arrival is None:
            return None
        username = arrival.identity.name or arrival.identity.subject if arrival.identity else ""
        site = core.external_logins.name_of(arrival.provider)
        return ArrivalInfo(
            site=site,
            username=username,
            problem=arrival.problem,
            new_users=core.external_logins.new_users(arrival.provider).value,
            is_waiting=arrival.is_waiting,
        )

    def session_of(user: User | None, request: Request | None = None) -> Session:
        login_message = core.own_settings.login_message()
        if user is None:
            return Session(
                user=None,
                login_message=login_message,
                guest_notice=core.access.guest_notice(),
                login_ways=[LoginWay(id=plugin, name=name) for plugin, name in core.external_logins.open()],
                arrival=arrival_info(request) if request else None,
                public=public_info([]),
            )
        libraries = [
            LibraryInfo.model_validate(
                {
                    "id": library.id,
                    "name": library.name,
                    "right": Permission[library.right.name].value,
                    "owner": library.owner
                    and OwnerInfo(username=library.owner.username, name=library.owner.name).model_dump(),
                    "is_shared": library.is_shared,
                }
            )
            for library in core.access.libraries(user)
        ]
        info = UserInfo(
            id=user.id,
            username=user.username,
            name=user.name,
            is_admin=user.is_admin,
            may_create=core.access.may_create(user),
        )
        projects = [
            ProjectInfo(id=project.id, name=project.name, libraries=list(project.libraries))
            for project in core.access.projects_of(user)
        ]
        public = public_info([library.id for library in libraries])
        return Session(user=info, login_message=login_message, libraries=libraries, projects=projects, public=public)

    @router.get("/health")
    def health() -> Health:
        return Health(status="ok")

    # Session

    @router.get("/session")
    def session(request: Request, response: Response) -> Session:
        """The current session. Without login, `user` is null."""
        user = core.session_user(request)
        if user is None and SESSION_COOKIE in request.cookies:
            forget_cookie(response)  # From now on, the browser can read what is public
        return session_of(user, request)

    @router.post("/session")
    def login(credentials: Credentials, request: Request, response: Response) -> Session:
        """Check the password and set the session cookie."""
        user, token = core.access.login(credentials.username, credentials.password, client_of(request))
        if credentials.connect:
            try:
                core.external_logins.connect(request, user)
            except BibliographError:
                core.access.logout(token)
                raise
        core.external_logins.forget(request, response)
        core.set_session_cookie(response, token)
        return session_of(user)

    @router.post("/session/guest")
    def login_guest(request: Request, response: Response) -> Session:
        """Log in as a new user without an account, if a plugin allows it."""
        user, token = core.access.login_guest(client_of(request))
        core.set_session_cookie(response, token)
        return session_of(user)

    @router.post("/session/account")
    def create_account(new: NewAccount, request: Request, response: Response) -> Session:
        """Create an account for who has just come back from another site. `user` is null if the user has to wait."""
        logins = core.external_logins
        user, token = logins.register(request, client_of(request), new.username, new.name, new.email)
        core.events.emit(UserRegistered(user=user.id))
        if token is None:
            return session_of(None, request)
        logins.forget(request, response)
        core.set_session_cookie(response, token)
        return session_of(user)

    @router.post("/session/external/{provider}")
    def begin_external_login(provider: str, start: LoginStart, request: Request, response: Response) -> LoginPage:
        """Prepare a login at another web site. The browser then opens the address."""
        address = core.external_logins.begin(provider, request, response, client_of(request), start.back)
        return LoginPage(address=address)

    @router.delete("/session/external", status_code=204)
    def forget_external_login(request: Request, response: Response) -> None:
        """Forget who has come back from another site, because the user does not want to connect this account."""
        core.external_logins.forget(request, response)

    @router.delete("/session", status_code=204)
    def logout(request: Request, response: Response) -> None:
        """End the session."""
        token = request.cookies.get(SESSION_COOKIE)
        if token:
            core.access.logout(token)
        forget_cookie(response)

    def forget_cookie(response: Response) -> None:
        response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="strict", secure=core.settings.secure_cookies)

    @router.get("/events", response_class=StreamingResponse)
    async def events(user: SessionUser, request: Request) -> StreamingResponse:
        """Events for this browser tab, as server-sent events."""
        return StreamingResponse(
            core.events.stream(user, lambda: core.still_logged_in(request)),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    # Plugins

    def running_for(user: User) -> list[Entry]:
        running = core.plugins.running()
        if not user.is_visitor:
            return running
        allowed = core.visitor_plugins()
        return [entry for entry in running if entry.id in allowed]

    @router.get("/active-plugins")
    def active_plugins(user: Reader) -> list[ActivePlugin]:
        """The running plugins that work for the user; those that others need come first."""
        plugins = []
        running = running_for(user)
        ids = {entry.id for entry in running}
        for entry in running:
            assert entry.manifest is not None
            dependencies = entry.manifest.dependencies
            plugins.append(
                ActivePlugin(
                    id=entry.id,
                    requires=dependencies.required,
                    late=dependencies.late,
                    optional=[each for each in dependencies.optional if each in ids or not user.is_visitor],
                    extensions=[
                        ActiveExtension(url=f"/api/v1/extensions/{entry.id}/{name}", needs=needs)
                        for name in entry.extensions
                        if ids.issuperset(needs := entry.extension_needs(name))
                    ],
                )
            )
        return plugins

    @router.get("/extensions/{plugin}/{path:path}", response_class=FileResponse)
    def extension(plugin: str, path: str, user: Reader) -> FileResponse:
        """A file in the directory `extensions` of a running plugin."""
        entry = next((entry for entry in running_for(user) if entry.id == plugin), None)
        if entry is not None:
            directory = (entry.directory / "extensions").resolve()
            file = (directory / path).resolve()
            if file.is_relative_to(directory) and file.is_file():
                media_type = "text/javascript" if file.suffix in (".js", ".mjs") else None
                return FileResponse(file, media_type=media_type, headers={"Cache-Control": "no-cache"})
        raise NotFound("There is no such file")

    @router.get("/plugins", dependencies=admin)
    def plugins() -> list[PluginInfo]:
        """All installed plugins."""
        return [
            PluginInfo(
                id=entry.id,
                name=entry.manifest.name if entry.manifest else entry.id,
                version=entry.manifest.version if entry.manifest else "",
                description=entry.manifest.description if entry.manifest else "",
                category=entry.manifest.category if entry.manifest else Category.OTHER,
                repository=entry.manifest.repository if entry.manifest else "",
                needs=entry.needs,
                optional=(entry.manifest.dependencies if entry.manifest else Dependencies()).optional,
                python_packages=entry.python_packages,
                node_packages=entry.manifest.packages.node if entry.manifest else {},
                has_readme=entry.readme is not None,
                required=core.plugins.is_required(entry.id),
                enabled=core.plugins.is_enabled(entry.id),
                status=entry.status,
                error=entry.error,
            )
            for entry in core.plugins.entries.values()
        ]

    @router.get("/plugins/{plugin}/readme", dependencies=admin)
    def plugin_readme(plugin: str) -> Readme:
        """What a plugin does, for the plugin manager."""
        entry = core.plugins.get(plugin)
        if entry.readme is None:
            raise NotFound(f"The plugin '{plugin}' has no {README}")
        return Readme(html=readme_html(entry.readme.read_text(encoding="utf-8")))

    @router.put("/plugins/{plugin}", dependencies=admin, status_code=204)
    async def switch_plugin(plugin: str, switch: PluginSwitch) -> None:
        """Switch a plugin on or off. Those that need it stop and start with it. Open clients follow without a reload."""
        await core.plugins.set_enabled(plugin, switch.enabled, switch.with_needed)
        core.events.emit(PluginsChanged())

    # Secrets

    @router.get("/secrets")
    def secrets(user: SessionUser) -> list[SecretInfo]:
        """The services that can use a secret, and whether one is stored for the user."""
        return [
            SecretInfo(
                id=service.id,
                labels=service.labels,
                scope=service.scope,
                description=service.description,
                help_url=service.help_url,
                stored=core.secrets.has(service.id, user),
                used_by=list(service.used_by(user)),
            )
            for service in core.secrets.services()
        ]

    @router.put("/secrets/{service}", status_code=204)
    def store_secret(service: str, secret: SecretValue, user: SessionUser) -> None:
        """Store or replace a secret."""
        core.secrets.set(service, user, secret.value)
        core.events.emit(SecretChanged(service=service, user=user.id))

    @router.delete("/secrets")
    def delete_secrets(user: SessionUser) -> SecretsDeleted:
        """Delete all secrets of the user, also those for services that are not offered any more."""
        stored = [
            service.id
            for service in core.secrets.services()
            if service.scope is SecretScope.USER and core.secrets.has(service.id, user)
        ]
        deleted = core.secrets.delete_all(user)
        for service_id in stored:
            core.events.emit(SecretChanged(service=service_id, user=user.id))
        return SecretsDeleted(deleted=deleted)

    @router.delete("/secrets/{service}", status_code=204)
    def delete_secret(service: str, user: SessionUser) -> None:
        """Delete a secret."""
        core.secrets.delete(service, user)
        core.events.emit(SecretChanged(service=service, user=user.id))

    return router
