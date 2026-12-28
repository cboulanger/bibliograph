"""Errors of this library. Their messages are for users and contain neither addresses nor keys."""

from zotero_storage import NotFound, Unavailable
from zotero_storage import StorageError as ReplicaError

__all__ = [
    "AccessDenied",
    "Cancelled",
    "LibraryChanged",
    "NotFound",
    "ObjectChanged",
    "Refused",
    "ReplicaError",
    "Unavailable",
]


class AccessDenied(ReplicaError):
    """The key does not exist, or does not allow this."""


class LibraryChanged(ReplicaError):
    """Somebody else has written to the library since the version that a request is based on."""


class ObjectChanged(ReplicaError):
    """The object in the replica is not the one that the caller has seen."""


class Refused(ReplicaError):
    """Zotero does not accept the content."""


class Cancelled(ReplicaError):
    """The caller has stopped the synchronization."""
