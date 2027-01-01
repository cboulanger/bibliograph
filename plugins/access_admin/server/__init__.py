"""Administration of users, groups, projects and libraries. Managers of a project can change that project."""

from typing import Annotated, Literal

from bibliograph.plugin_api import (
    LOCAL,
    Access,
    ClientEvent,
    CurrentUser,
    EntryFunctions,
    Forbidden,
    InvalidRequest,
    LibrariesChanged,
    Library,
    LibraryProvider,
    LibrarySettings,
    LookUp,
    NotFound,
    Permission,
    PluginSettings,
    Right,
    SettingField,
    Trial,
    User,
    UserRegistered,
    delete,
    get,
    on,
    post,
    put,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field, JsonValue

ROLES = {"viewer": Right.VIEW, "editor": Right.EDIT, "manager": Right.MANAGE}
ROLE_NAMES = {right: name for name, right in ROLES.items()}
OWNER = "owner"
"""The role with which a library is handed over"""


class UserInfo(BaseModel):
    """A user."""

    id: str
    username: str
    name: str
    email: str
    is_admin: bool
    is_active: bool
    provider: str | None
    """ID of the plugin that checks the password, null if it is stored here"""
    may_create: bool
    """Whether the user may create libraries. Administrators may in any case"""
    is_waiting: bool
    """The user has created the account, and waits for approval"""


class PersonInfo(BaseModel):
    """A user in a group."""

    username: str
    name: str


class MemberInfo(PersonInfo):
    """A user in a project."""

    role: str


class GroupInfo(BaseModel):
    """A group."""

    id: str
    name: str
    provider: str | None
    members: list[PersonInfo]


class ProjectLibraryInfo(BaseModel):
    """A library in a project."""

    id: str
    name: str
    read_only: bool


class ProjectInfo(BaseModel):
    """A project that the user may change."""

    id: str
    name: str
    members: list[MemberInfo]
    libraries: list[ProjectLibraryInfo]


class LibraryInfo(BaseModel):
    """A library."""

    id: str
    name: str
    kind: str
    admin_only: bool = False
    """It cannot belong to a project"""
    owner: PersonInfo | None = None
    people: int = 0
    """With how many users it is shared"""
    projects: int = 0
    """To how many projects it belongs. Only administrators get this and the two before"""


class KindInfo(BaseModel):
    """A kind of library that can be created."""

    id: str
    label: str
    """Name of the other system. Empty for local libraries"""


class Overview(BaseModel):
    """Everything that the user may administrate."""

    is_admin: bool
    users: list[UserInfo] = []
    """Only for administrators, like groups and kinds"""
    groups: list[GroupInfo] = []
    projects: list[ProjectInfo]
    libraries: list[LibraryInfo]
    """Those that the user can add to projects"""
    kinds: list[KindInfo] = []


class NewUser(BaseModel):
    """A user to create."""

    username: str = Field(max_length=200)
    password: str = Field(max_length=1000, repr=False)
    name: str = Field(default="", max_length=200)


class UserChange(BaseModel):
    """New values for a user."""

    name: str = Field(max_length=200)
    email: str = Field(default="", max_length=200)
    is_admin: bool
    is_active: bool
    may_create: bool | None = None
    """Null leaves it as it is"""


class Approval(BaseModel):
    """What an administrator has decided about a new user."""

    is_approved: bool


class Password(BaseModel):
    """A new password."""

    password: str = Field(max_length=1000, repr=False)


class OwnPassword(BaseModel):
    """What a user enters to change the password."""

    old: str = Field(default="", max_length=1000, repr=False)
    """Not necessary if there is none, because the user logs in with an account at another site"""
    new: str = Field(max_length=1000, repr=False)


class OwnPasswordInfo(BaseModel):
    """Whether the user has a password."""

    state: Literal["stored", "missing", "elsewhere"]
    """`missing`: the user can set one. `elsewhere`: another system checks it"""


class Name(BaseModel):
    """The name of something new, or a new name."""

    name: str = Field(max_length=200)


class NewLibrary(BaseModel):
    """A library to create."""

    id: str
    name: str = Field(default="", max_length=200)
    kind: str = LOCAL


class Membership(BaseModel):
    """Whether a user belongs to a group."""

    username: str
    is_member: bool


class Role(BaseModel):
    """The role of a user in a project."""

    username: str
    role: str | None
    """Null removes the user"""


class Sharing(BaseModel):
    """Who can reach a library."""

    owner: PersonInfo | None
    people: list[MemberInfo]
    """With whom it is shared, as viewers, editors or managers"""
    projects: list[str]
    """Names of the projects whose members reach it. Only those that the user belongs to, unless it is an administrator"""
    other_projects: int
    """How many more there are"""
    can_hand_over: bool
    """Whether the user can choose another owner"""
    notice: dict[str, str]
    """What to know before others can use the library, by language"""


class LibraryLink(BaseModel):
    """Whether a library belongs to a project."""

    library: str
    is_member: bool = True
    read_only: bool = False


class Created(BaseModel):
    """ID of something new."""

    id: str


class SettingsInfo(BaseModel):
    """The settings of a plugin for the whole installation."""

    plugin: str
    fields: list[SettingField]
    values: dict[str, JsonValue]
    changed: list[str]
    """The settings that are not at their default"""
    can_check: bool
    """Whether the plugin can try its settings"""


class LibrarySettingsInfo(SettingsInfo):
    """The settings that a plugin has for a library."""

    library: str
    plugin_name: str
    stored: list[str]
    """The passwords and keys that are stored. Their values stay on the server"""
    for_managers: bool
    """Whether managers of the library can change them too"""


class CheckResult(BaseModel):
    """What a plugin says about its settings."""

    message: str


class EntryValues(BaseModel):
    """An entry of a list in the settings of a plugin."""

    values: dict[str, Annotated[str, Field(max_length=2000)]]


class EntryTrial(EntryValues):
    """An entry to try."""

    text: str = Field(max_length=1000)


class AccessChanged(ClientEvent, name="access_admin.changed"):
    """Rights may have changed. It tells nothing else, because everybody receives it."""

    def visible_to(self, user: User, access: Access) -> bool:
        return True


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @get("/overview")
    def overview(self, user: CurrentUser) -> Overview:
        """What the user may administrate. Empty for most users."""
        access = self.context.access
        projects = [
            ProjectInfo(
                id=project.id,
                name=project.name,
                members=[
                    MemberInfo(username=member.user.username, name=member.user.name, role=ROLE_NAMES[member.role])
                    for member in access.members(project.id)
                ],
                libraries=[
                    ProjectLibraryInfo(id=library.id, name=library.name, read_only=library.read_only)
                    for library in access.project_libraries(project.id)
                ],
            )
            for project in access.projects()
            if self._may_manage(user, project.id)
        ]
        if not user.is_admin:
            own = self._managed(user)
            return Overview(
                is_admin=False,
                projects=projects,
                libraries=[each for each in self._libraries() if each.id in own] if projects else [],
            )
        others = [
            KindInfo(id=provider.kind, label=provider.label or provider.kind)
            for provider in self.context.services(LibraryProvider)
        ]
        return Overview(
            is_admin=True,
            users=[
                UserInfo(
                    id=account.user.id,
                    username=account.user.username,
                    name=account.user.name,
                    email=account.user.email,
                    is_admin=account.user.is_admin,
                    is_active=account.is_active,
                    provider=account.provider,
                    may_create=account.may_create,
                    is_waiting=account.is_waiting,
                )
                for account in access.accounts()
            ],
            groups=[
                GroupInfo(
                    id=group.id,
                    name=group.name,
                    provider=group.provider,
                    members=[PersonInfo(username=member.username, name=member.name) for member in members],
                )
                for group, members in access.all_groups()
            ],
            projects=projects,
            libraries=self._libraries(with_people=True),
            kinds=[KindInfo(id=LOCAL, label=""), *sorted(others, key=lambda kind: kind.label.casefold())],
        )

    def _libraries(self, with_people: bool = False) -> list[LibraryInfo]:
        access = self.context.access
        found = []
        for each in self.context.libraries.list():
            info = LibraryInfo(id=each.id, name=each.name, kind=each.kind, admin_only=each.admin_only)
            if with_people:
                info.owner = _person(access.owner(each.id))
                info.people = len(access.people(each.id))
                info.projects = len(access.projects_with(each.id))
            found.append(info)
        return found

    # Users

    @post("/users", Permission.ADMIN)
    def add_user(self, new: NewUser) -> Created:
        """Create a user."""
        user = self.context.access.add_user(new.username, new.password, new.name)
        self.context.emit(AccessChanged())
        return Created(id=user.id)

    @put("/users/{user_id}", Permission.ADMIN, status_code=204)
    def update_user(self, user_id: str, change: UserChange, user: CurrentUser) -> None:
        """Change a user, or lock the user out."""
        if user_id == user.id and not (change.is_admin and change.is_active):
            # So there is always an administrator left
            raise InvalidRequest("You cannot take away your own rights. Another administrator can do that")
        access = self.context.access
        if not change.is_active and any(each.is_waiting and each.user.id == user_id for each in access.accounts()):
            raise InvalidRequest("Please approve or refuse this user first")
        access.update_user(user_id, change.name, change.email, change.is_admin, change.may_create)
        if change.is_active:
            access.activate_user(user_id)
        else:
            access.deactivate_user(user_id)
        self.context.emit(AccessChanged())

    @put("/users/{user_id}/approval", Permission.ADMIN, status_code=204)
    def decide_about_user(self, user_id: str, approval: Approval) -> None:
        """Let a user in who has created an account, or refuse this. Then the user stays locked out."""
        access = self.context.access
        if not any(each.is_waiting and each.user.id == user_id for each in access.accounts()):
            raise InvalidRequest("This user is not waiting any more")
        if approval.is_approved:
            access.activate_user(user_id)
        else:
            access.deactivate_user(user_id)
        self.context.emit(AccessChanged())

    @on(UserRegistered)
    def show_new_user(self, event: UserRegistered) -> None:
        """Somebody has created an account, so administrators see it."""
        self.context.emit(AccessChanged())

    @put("/users/{user_id}/password", Permission.ADMIN, status_code=204)
    def set_password(self, user_id: str, password: Password) -> None:
        """Give a user a new password."""
        self.context.access.set_password(user_id, password.password)

    @get("/own-password")
    def own_password(self, user: CurrentUser) -> OwnPasswordInfo:
        """Whether the user of this session has a password."""
        has_password = self.context.access.has_password(user)
        return OwnPasswordInfo(state="elsewhere" if has_password is None else "stored" if has_password else "missing")

    @put("/own-password", status_code=204)
    def change_own_password(self, passwords: OwnPassword, user: CurrentUser) -> None:
        """Change the password of the user of this session. All sessions end, unless it is the first password."""
        if self.context.access.has_password(user) is False:
            self.context.access.set_first_password(user, passwords.new)
            return
        self.context.access.change_password(user, passwords.old, passwords.new)

    # Groups

    @post("/groups", Permission.ADMIN)
    def add_group(self, new: Name) -> Created:
        """Create a group."""
        group = self.context.access.add_group(new.name)
        self.context.emit(AccessChanged())
        return Created(id=group.id)

    @put("/groups/{group_id}", Permission.ADMIN, status_code=204)
    def rename_group(self, group_id: str, change: Name) -> None:
        """Rename a group."""
        self.context.access.rename_group(group_id, change.name)
        self.context.emit(AccessChanged())

    @put("/groups/{group_id}/members", Permission.ADMIN, status_code=204)
    def set_group_member(self, group_id: str, membership: Membership) -> None:
        """Add a user to a group, or remove the user."""
        user = self._find_user(membership.username)
        self.context.access.set_group_member(group_id, user.id, membership.is_member)
        self.context.emit(AccessChanged())

    @delete("/groups/{group_id}", Permission.ADMIN, status_code=204)
    def delete_group(self, group_id: str) -> None:
        """Delete a group."""
        self.context.access.delete_group(group_id)
        self.context.emit(AccessChanged())

    # Projects

    @post("/projects", Permission.ADMIN)
    def add_project(self, new: Name) -> Created:
        """Create a project."""
        project = self.context.access.add_project(new.name)
        self.context.emit(AccessChanged())
        return Created(id=project.id)

    @put("/projects/{project_id}", status_code=204)
    def rename_project(self, project_id: str, change: Name, user: CurrentUser) -> None:
        """Rename a project."""
        self._require_manager(user, project_id)
        self.context.access.rename_project(project_id, change.name)
        self.context.emit(AccessChanged())

    @delete("/projects/{project_id}", Permission.ADMIN, status_code=204)
    def delete_project(self, project_id: str) -> None:
        """Delete a project. Its libraries stay."""
        self.context.access.delete_project(project_id)
        self.context.emit(AccessChanged())

    @put("/projects/{project_id}/members", status_code=204)
    def set_role(self, project_id: str, role: Role, user: CurrentUser) -> None:
        """Add a user to a project, change the role, or remove the user."""
        self._require_manager(user, project_id)
        if role.role is not None and role.role not in ROLES:
            raise InvalidRequest(f"There is no role '{role.role}'")
        member = self._find_user(role.username)
        self.context.access.set_member(project_id, member.id, ROLES[role.role] if role.role else None)
        self.context.emit(AccessChanged())

    @put("/projects/{project_id}/libraries", status_code=204)
    def set_library(self, project_id: str, link: LibraryLink, user: CurrentUser) -> None:
        """Add a library to a project, remove it, or change whether it is read-only there."""
        self._require_manager(user, project_id)
        access = self.context.access
        if not link.is_member:
            access.remove_library(project_id, link.library)
        else:
            if not user.is_admin:
                # Otherwise a manager could lift the limit "read-only" of a library that belongs to others
                access.require(user, link.library, Right.MANAGE)
            access.set_library(project_id, link.library, link.read_only)
        self.context.emit(AccessChanged())

    # Libraries

    @post("/libraries", Permission.ADMIN)
    def add_library(self, new: NewLibrary) -> Created:
        """Create a library. Nobody can reach it until it has an owner, is shared or belongs to a project."""
        kinds = {LOCAL, *(provider.kind for provider in self.context.services(LibraryProvider))}
        if new.kind not in kinds:
            raise InvalidRequest(f"There is no kind of library '{new.kind}'")
        library = self.context.libraries.add(new.id, new.name, new.kind)
        self.context.emit(AccessChanged())
        return Created(id=library.id)

    @post("/own-libraries")
    def add_own_library(self, new: Name, user: CurrentUser) -> Created:
        """Create a library of Bibliograph that belongs to the user."""
        self.context.access.require_creator(user)
        library = self.context.libraries.add_for(user, new.name)
        self.context.emit(AccessChanged())
        return Created(id=library.id)

    @put("/libraries/{library_id}", status_code=204)
    def rename_library(self, library_id: str, change: Name, user: CurrentUser) -> None:
        """Rename a library. Its managers can do this too."""
        self._require_library_manager(user, library_id)
        self.context.libraries.rename(library_id, change.name)
        self.context.emit(AccessChanged())

    @delete("/libraries/{library_id}", status_code=204)
    def delete_library(self, library_id: str, user: CurrentUser) -> None:
        """Delete a library with everything in it. Its owner can do this too."""
        self._require_owner(user, library_id)
        self.context.libraries.delete(library_id)
        self.context.emit(AccessChanged())

    # Sharing

    @get("/libraries/{library_id}/sharing")
    def sharing(self, library_id: str, user: CurrentUser) -> Sharing:
        """Who can reach a library. For its managers and for administrators."""
        self._require_library_manager(user, library_id)
        access = self.context.access
        library = self.context.libraries.get(library_id)
        provider = self._provider_of(library)
        projects = access.projects_with(library_id)
        known = [
            project.name for project in projects if user.is_admin or access.project_role(user, project.id) is not None
        ]
        return Sharing(
            owner=_person(access.owner(library_id)),
            people=[
                MemberInfo(username=member.user.username, name=member.user.name, role=ROLE_NAMES[member.role])
                for member in access.people(library_id)
            ],
            projects=known,
            other_projects=len(projects) - len(known),
            can_hand_over=self._is_owner(user, library_id),
            notice=provider.sharing_notice(library) if provider else {},
        )

    @put("/libraries/{library_id}/people", status_code=204)
    def share_library(self, library_id: str, role: Role, user: CurrentUser) -> None:
        """Share a library with a user, change what the user may do, or share it no longer. The role `owner` hands it over."""
        self._require_library_manager(user, library_id)
        access = self.context.access
        if role.role is None:
            access.share(library_id, self._find_user(role.username).id, None)
        elif role.role == OWNER:
            self._require_owner(user, library_id)
            self._hand_over(library_id, access.find_user(role.username.strip()))
        elif role.role in ROLES:
            access.share(library_id, access.find_user(role.username.strip()).id, ROLES[role.role])
        else:
            raise InvalidRequest(f"There is no role '{role.role}'")
        self.context.emit(AccessChanged())

    @on(LibrariesChanged)
    def show_libraries(self, event: LibrariesChanged) -> None:
        """Another plugin has added a library."""
        self.context.emit(AccessChanged())

    # Settings of plugins

    @get("/plugin-settings", Permission.ADMIN)
    def plugin_settings(self) -> list[SettingsInfo]:
        """The settings of all running plugins that have any."""
        return [
            SettingsInfo(
                plugin=settings.plugin_id,
                fields=list(settings.fields),
                values=settings.values(),
                changed=settings.stored(),
                can_check=settings.check is not None,
            )
            for settings in self.context.services(PluginSettings)
        ]

    @put("/plugin-settings/{plugin}", Permission.ADMIN, status_code=204)
    def change_plugin_settings(self, plugin: str, values: dict[str, JsonValue]) -> None:
        """Change settings of a plugin. Null returns to the default."""
        self._settings_of(plugin).change(values)

    @post("/plugin-settings/{plugin}/check", Permission.ADMIN)
    def check_plugin_settings(self, plugin: str) -> CheckResult:
        """Let a plugin try its settings, for example connect with a server."""
        check = self._settings_of(plugin).check
        if check is None:
            raise NotFound("This plugin cannot check its settings")
        return CheckResult(message=check())

    @post("/plugin-settings/{plugin}/{field}/look-up", Permission.ADMIN)
    def look_up_entry(self, plugin: str, field: str, entry: EntryValues) -> LookUp:
        """Let a plugin complete an entry of a list, which does not have to be stored."""
        look_up = self._entry_functions(plugin, field).look_up
        if look_up is None:
            raise NotFound("This plugin cannot complete entries")
        return look_up(entry.values)

    @post("/plugin-settings/{plugin}/{field}/try", Permission.ADMIN)
    def try_entry(self, plugin: str, field: str, entry: EntryTrial) -> Trial:
        """Let a plugin try an entry of a list, which does not have to be stored."""
        try_out = self._entry_functions(plugin, field).try_out
        if try_out is None:
            raise NotFound("This plugin cannot try entries")
        return try_out(entry.values, entry.text)

    # Settings of libraries

    @get("/library-settings")
    def library_settings(self, user: CurrentUser) -> list[LibrarySettingsInfo]:
        """The settings that plugins have for libraries, as far as the user can change them."""
        own = self._managed(user)
        found = []
        for library in self.context.libraries.list():
            if not (user.is_admin or library.id in own):
                continue
            for settings in self._settings_for(library):
                fields = self._fields_for(settings, library.id, user)
                if not fields:
                    continue
                shown = {field.id for field in fields}
                values = settings.of(library.id)
                found.append(
                    LibrarySettingsInfo(
                        library=library.id,
                        plugin=settings.plugin_id,
                        plugin_name=self.context.plugin_name(settings.plugin_id),
                        for_managers=settings.for_managers,
                        fields=list(fields),
                        values={name: value for name, value in values.values().items() if name in shown},
                        changed=[name for name in values.stored() if name in shown],
                        stored=[name for name in values.stored_secrets() if name in shown],
                        can_check=settings.check is not None,
                    )
                )
        return found

    @put("/library-settings/{library_id}/{plugin}", status_code=204)
    def change_library_settings(
        self, library_id: str, plugin: str, values: dict[str, JsonValue], user: CurrentUser
    ) -> None:
        """Change settings of a library. Null returns to the default, and deletes a password or key.

        Managers of the library can do this too if the plugin allows it.
        """
        settings = self._library_settings_of(library_id, plugin, user)
        allowed = {field.id for field in self._fields_for(settings, library_id, user)}
        for field in settings.fields:
            if field.id in values and field.id not in allowed:
                who = "the owner of the library" if field.changed_by == "owner" else "administrators"
                raise Forbidden(f"Only {who} can change '{field.labels['en']}'")
        settings.change(library_id, values)
        self.context.emit(AccessChanged())

    @post("/library-settings/{library_id}/{plugin}/check")
    def check_library_settings(self, library_id: str, plugin: str, user: CurrentUser) -> CheckResult:
        """Let a plugin try the settings of a library, for example connect with the other system."""
        check = self._library_settings_of(library_id, plugin, user).check
        if check is None:
            raise NotFound("This plugin cannot check its settings")
        return CheckResult(message=check(library_id))

    # Helpers

    def _managed(self, user: User) -> set[str]:
        """The IDs of the libraries that the user manages."""
        return {each.id for each in self.context.access.libraries(user) if each.right is Right.MANAGE}

    def _settings_for(self, library: Library) -> list[LibrarySettings]:
        return [
            settings
            for settings in self.context.services(LibrarySettings)
            if settings.kinds is None or library.kind in settings.kinds
        ]

    def _fields_for(self, settings: LibrarySettings, library_id: str, user: User) -> tuple[SettingField, ...]:
        """The settings that a manager of the library or an administrator can change."""
        owner = self.context.access.owner(library_id)
        return settings.fields_for(is_admin=user.is_admin, is_owner=owner == user, has_owner=owner is not None)

    def _library_settings_of(self, library_id: str, plugin: str, user: User) -> LibrarySettings:
        """The settings, if the user can change any of them."""
        self._require_library_manager(user, library_id)
        for settings in self._settings_for(self.context.libraries.get(library_id)):
            if settings.plugin_id == plugin:
                if not self._fields_for(settings, library_id, user):
                    raise Forbidden("Only administrators can change these settings")
                return settings
        raise NotFound("This plugin has no settings for the library")

    def _settings_of(self, plugin: str) -> PluginSettings:
        for settings in self.context.services(PluginSettings):
            if settings.plugin_id == plugin:
                return settings
        raise NotFound("This plugin has no settings")

    def _entry_functions(self, plugin: str, field: str) -> EntryFunctions:
        return self._settings_of(plugin).entry_functions.get(field, EntryFunctions())

    def _find_user(self, username: str) -> User:
        """Also a user who is locked out, who may have to be removed."""
        wanted = username.strip().casefold()
        for account in self.context.access.accounts():
            if account.user.username.casefold() == wanted:
                return account.user
        raise NotFound(f"There is no user '{username}'")

    def _is_owner(self, user: User, library_id: str) -> bool:
        """Whether the user may decide everything about a library. Administrators may, although they cannot open it."""
        return user.is_admin or self.context.access.owner(library_id) == user

    def _require_owner(self, user: User, library_id: str) -> None:
        self._require_library_manager(user, library_id)
        if not self._is_owner(user, library_id):
            raise Forbidden("Only the owner of the library can do this")

    def _require_library_manager(self, user: User, library_id: str) -> None:
        if user.is_admin:
            self.context.libraries.get(library_id)
            return
        self.context.access.require(user, library_id, Right.MANAGE)
        if self.context.access.is_guest(user):
            raise Forbidden("Guests cannot do this")

    def _hand_over(self, library_id: str, user: User) -> None:
        if self.context.access.owner(library_id) == user:
            return
        library = self.context.libraries.get(library_id)
        provider = self._provider_of(library)
        if provider:
            provider.check_owner(library, user)
        self.context.access.set_owner(library_id, user.id)
        if provider:
            provider.owner_changed(library)

    def _provider_of(self, library: Library) -> LibraryProvider | None:
        """The plugin to which a library belongs, None for those of Bibliograph."""
        found = (each for each in self.context.services(LibraryProvider) if each.kind == library.kind)
        return next(found, None)

    def _may_manage(self, user: User, project_id: str) -> bool:
        return user.is_admin or self.context.access.project_role(user, project_id) is Right.MANAGE

    def _require_manager(self, user: User, project_id: str) -> None:
        if not self._may_manage(user, project_id):
            raise Forbidden("Only managers of the project can do this")
        if all(project.id != project_id for project in self.context.access.projects()):
            raise NotFound("There is no such project")


def _person(user: User | None) -> PersonInfo | None:
    return PersonInfo(username=user.username, name=user.name) if user else None
