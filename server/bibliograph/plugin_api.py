"""Everything that server plugins may use of Bibliograph.

Plugins import nothing else from `bibliograph`, and nothing from each other. Incompatible changes here increase
`PLUGIN_API_VERSION`.
"""

from typing import Annotated

from fastapi import Depends
from fastapi_jobqueue import Job, JobContext

from bibliograph.access import (
    Access,
    ExternalUser,
    Group,
    LibraryAccess,
    LoginProvider,
    Project,
    Right,
    User,
)
from bibliograph.core import current_user
from bibliograph.database import Database
from bibliograph.errors import (
    BibliographError,
    Conflict,
    Forbidden,
    InvalidRequest,
    LibraryUnavailable,
    NotFound,
    SecretRequired,
)
from bibliograph.events import ClientEvent, Event, LibraryEvent
from bibliograph.libraries import LOCAL, Library
from bibliograph.library_api import (
    Changes,
    Creator,
    Entity,
    EntityKind,
    FieldInfo,
    Folder,
    FolderChange,
    Item,
    ItemChange,
    ItemContent,
    ItemPage,
    ItemQuery,
    ItemRow,
    Labels,
    LibraryChanged,
    LibraryContent,
    LibraryProvider,
    LibraryStore,
    RemoteChanges,
    RemoteFolder,
    RemoteItem,
    RemoteLibrary,
    RemoteResult,
    Schema,
    ShownCreator,
    SortKey,
    Status,
    TypeInfo,
    WriteResult,
)
from bibliograph.runtime.annotations import (
    File,
    Permission,
    delete,
    get,
    job,
    migration,
    on,
    on_start,
    patch,
    post,
    provides,
    put,
)
from bibliograph.runtime.manifest import PLUGIN_API_VERSION
from bibliograph.runtime.plugin import Plugin, PluginContext
from bibliograph.secret_store import SecretScope, SecretService

CurrentUser = Annotated[User, Depends(current_user)]
"""Type of a route parameter that receives the user of the request"""

__all__ = [
    "LOCAL",
    "PLUGIN_API_VERSION",
    "Access",
    "BibliographError",
    "Changes",
    "ClientEvent",
    "Conflict",
    "Creator",
    "CurrentUser",
    "Database",
    "Entity",
    "EntityKind",
    "Event",
    "ExternalUser",
    "FieldInfo",
    "File",
    "Folder",
    "FolderChange",
    "Forbidden",
    "Group",
    "InvalidRequest",
    "Item",
    "ItemChange",
    "ItemContent",
    "ItemPage",
    "ItemQuery",
    "ItemRow",
    "Job",
    "JobContext",
    "Labels",
    "Library",
    "LibraryAccess",
    "LibraryChanged",
    "LibraryContent",
    "LibraryEvent",
    "LibraryProvider",
    "LibraryStore",
    "LibraryUnavailable",
    "LoginProvider",
    "NotFound",
    "Permission",
    "Plugin",
    "PluginContext",
    "Project",
    "RemoteChanges",
    "RemoteFolder",
    "RemoteItem",
    "RemoteLibrary",
    "RemoteResult",
    "Right",
    "Schema",
    "SecretRequired",
    "SecretScope",
    "SecretService",
    "ShownCreator",
    "SortKey",
    "Status",
    "TypeInfo",
    "User",
    "WriteResult",
    "delete",
    "get",
    "job",
    "migration",
    "on",
    "on_start",
    "patch",
    "post",
    "provides",
    "put",
]
