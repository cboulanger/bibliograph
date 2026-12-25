"""Errors of this library. Their messages are for users and contain neither addresses nor keys."""


class ReplicaError(Exception):
    """Base class of all errors."""


class Unavailable(ReplicaError):
    """Zotero or a storage for files cannot be reached, or answers with an error. Try again later."""


class AccessDenied(ReplicaError):
    """The key does not exist, or does not allow this."""


class NotFound(ReplicaError):
    """There is no such library, object or file."""


class LibraryChanged(ReplicaError):
    """Somebody else has written to the library since the version that a request is based on."""


class ObjectChanged(ReplicaError):
    """The object in the replica is not the one that the caller has seen."""


class Refused(ReplicaError):
    """Zotero does not accept the content."""


class Cancelled(ReplicaError):
    """The caller has stopped the synchronization."""
