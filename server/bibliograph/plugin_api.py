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
from bibliograph.libraries import Library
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
    "PLUGIN_API_VERSION",
    "Access",
    "BibliographError",
    "ClientEvent",
    "Conflict",
    "CurrentUser",
    "Database",
    "Event",
    "ExternalUser",
    "File",
    "Forbidden",
    "Group",
    "InvalidRequest",
    "Job",
    "JobContext",
    "Library",
    "LibraryAccess",
    "LibraryEvent",
    "LibraryUnavailable",
    "LoginProvider",
    "NotFound",
    "Permission",
    "Plugin",
    "PluginContext",
    "Project",
    "Right",
    "SecretRequired",
    "SecretScope",
    "SecretService",
    "User",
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
