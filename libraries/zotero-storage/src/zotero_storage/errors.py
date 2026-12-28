"""Errors of this library. Their messages are for users and contain neither addresses nor keys."""


class StorageError(Exception):
    """Base class of all errors, also of packages that build on this one."""


class Unavailable(StorageError):
    """A storage or service cannot be reached, or answers with an error. Try again later."""


class NotFound(StorageError):
    """There is no such file or object."""
