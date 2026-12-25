"""Turns the errors of `zotero_replica` into those that the API knows."""

from collections.abc import Iterator
from contextlib import contextmanager

import zotero_replica
from bibliograph.plugin_api import BibliographError, Conflict, Forbidden, InvalidRequest, NotFound, ServiceUnavailable

_ERRORS: list[tuple[type[zotero_replica.ReplicaError], type[BibliographError]]] = [
    (zotero_replica.AccessDenied, Forbidden),
    (zotero_replica.NotFound, NotFound),
    (zotero_replica.LibraryChanged, Conflict),
    (zotero_replica.ObjectChanged, Conflict),
    (zotero_replica.Refused, InvalidRequest),
]


@contextmanager
def translated() -> Iterator[None]:
    """Raise errors of Bibliograph instead of those of the library. Both have messages for users."""
    try:
        yield
    except zotero_replica.ReplicaError as error:
        for known, own in _ERRORS:
            if isinstance(error, known):
                raise own(str(error)) from error
        raise ServiceUnavailable(str(error)) from error
