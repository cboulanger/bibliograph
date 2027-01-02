"""Access to a library through Zotero's web API, on top of Pyzotero.

Pyzotero builds the requests, waits when Zotero asks for it, and uploads files. This module adds what a synchronization
needs: the version that belongs to each answer, a result for each object, downloads that do not fill the memory, and errors
without addresses in their messages.
"""

import hashlib
import os
import shutil
import tempfile
import time
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import cast

import httpx2
from pyzotero import errors as zotero_errors
from pyzotero import zotero

from .errors import AccessDenied, LibraryChanged, NotFound, Refused, Unavailable
from .model import Author, Authorship, Data, Json, Kind, LibraryId

ENDPOINT = "https://api.zotero.org"
BATCH_SIZE = 50
"""Zotero accepts and returns this many objects at once"""
PAGE_SIZE = 100
ATTEMPTS = 3
TIMEOUT = 60.0

_PATHS = {Kind.COLLECTION: "collections", Kind.SEARCH: "searches", Kind.ITEM: "items"}
_KEYS = {Kind.COLLECTION: "collectionKey", Kind.SEARCH: "searchKey", Kind.ITEM: "itemKey"}


class Limit(StrEnum):
    """Why nothing can be written."""

    NO_KEY = "no_key"
    OTHER_USER = "other_user"
    """The library belongs to another user than the key"""
    KEY = "key"
    """The key has no right to write"""
    ROLE = "role"
    """The group does not let the owner of the key edit, for example because only administrators may"""


@dataclass(frozen=True)
class KeyAccess:
    """What the key allows in the library."""

    username: str
    """Empty without a key"""
    library_name: str
    can_read: bool
    can_write: bool
    can_write_files: bool
    can_read_notes: bool
    limit: Limit | None = None
    """Null if `can_write`"""


@dataclass(frozen=True)
class ReachedLibrary:
    """A library that a key can read."""

    library: LibraryId
    name: str
    """For the library of a user, the name of the user"""
    is_public: bool
    items: int | None
    """How many items Zotero counts, None if it does not say"""
    can_write: bool


@dataclass(frozen=True)
class KeyLibraries:
    """To whom a key belongs, and what can be read with it."""

    username: str
    user_id: int
    libraries: list[ReachedLibrary]
    """The library of the user first, then groups by name"""


@dataclass(frozen=True)
class Written:
    """What Zotero says about objects that were sent. The numbers are places in the list of objects."""

    version: int
    """Version of the library after the request"""
    saved: dict[int, Data]
    """The objects as Zotero has stored them, with `version`"""
    unchanged: frozenset[int]
    failed: dict[int, tuple[int, str]]
    """Status such as 412, and the reason"""


@dataclass(frozen=True)
class Page:
    """A part of the objects that a query has found."""

    total: int
    version: int
    objects: list[Data]
    """The whole objects of the web API, with `data` and `meta`"""


@dataclass(frozen=True)
class Download:
    """A file from Zotero's storage."""

    is_archive: bool
    """The file is a ZIP archive with a web page and what belongs to it"""


class Remote:
    """One library, with one key. Use it in one thread at a time."""

    def __init__(
        self,
        library: LibraryId,
        api_key: str | None = None,
        *,
        endpoint: str = ENDPOINT,
        client: httpx2.Client | None = None,
    ):
        """
        Args:
            library: The library
            api_key: Without a key, only public libraries can be read
            endpoint: Address of the web API, for another server with the same interface
            client: Sends the requests. None: a new one, which `close` closes. It has to follow redirections
        """
        self.library = library
        self._own_client = None if client else httpx2.Client(follow_redirects=True, timeout=TIMEOUT)
        self._client = client or cast(httpx2.Client, self._own_client)
        self._api_key = api_key
        self._zotero = zotero.Zotero(str(library.number), library.kind, api_key, client=self._client)
        self._zotero.endpoint = endpoint.rstrip("/")

    def close(self) -> None:
        """Close the connections."""
        if self._own_client:
            self._own_client.close()

    # Library and key

    def access(self) -> KeyAccess:
        """What the key allows. Zotero has the last word when something is written.

        Raises:
            AccessDenied: If the key does not exist or the library is not public
        """
        name, may_edit, may_edit_files = "", True, True
        own: Data
        group: Data = {}
        if self.library.kind == "group":
            group = _object(self._get_json(f"groups/{self.library.number}").get("data"))
            name = str(group.get("name", ""))
        if not self._api_key:
            self.query(Kind.ITEM, {"limit": 1})
            return KeyAccess("", name, True, False, False, True, Limit.NO_KEY)
        key = self._get_json("keys/current")
        rights = _object(key.get("access"))
        user_id = key.get("userID")
        if self.library.kind == "group":
            own = _group_rights(rights, self.library.number)
            may_edit = _may_edit(group, user_id, "libraryEditing")
            may_edit_files = group.get("fileEditing") != "none" and _may_edit(group, user_id, "fileEditing")
        else:
            own = _object(rights.get("user")) if user_id == self.library.number else {}
        limit = None
        if self.library.kind == "user" and user_id != self.library.number:
            limit = Limit.OTHER_USER
        elif own.get("write") is not True:
            limit = Limit.KEY
        elif not may_edit:
            limit = Limit.ROLE
        can_write = limit is None
        return KeyAccess(
            username=str(key.get("username", "")),
            library_name=name or str(key.get("username", "")),
            can_read=own.get("library") is True or self._is_public(),
            can_write=can_write,
            can_write_files=can_write and may_edit_files and own.get("files", True) is not False,
            can_read_notes=own.get("notes", True) is not False,
            limit=limit,
        )

    def owner(self) -> tuple[int, str]:
        """The number and the name of the user to whom the key belongs.

        Raises:
            AccessDenied: If the key does not exist
        """
        key = self._get_json("keys/current")
        return int(str(key.get("userID"))), str(key.get("username", ""))

    def _is_public(self) -> bool:
        try:
            self.query(Kind.ITEM, {"limit": 1})
        except AccessDenied:
            return False
        return True

    # Reading

    def versions(self, kind: Kind, since: int) -> tuple[dict[str, int], int]:
        """The versions of all objects that have changed, and that of the library."""
        call = {
            Kind.COLLECTION: self._zotero.collections,
            Kind.SEARCH: self._zotero.searches,
            Kind.ITEM: self._zotero.items,
        }[kind]
        found = self._try(lambda: call(format="versions", since=since, limit=None, **_trash(kind)))
        # An empty object arrives as an empty list
        return (dict(found) if isinstance(found, dict) else {}), self._version()

    def objects(self, kind: Kind, keys: Sequence[str]) -> tuple[list[Data], int]:
        """Up to 50 objects as they are now, each with its `version`, and the version of the library."""
        page = self.query_objects(kind, keys)
        return [data_of(each) for each in page.objects], page.version

    def query_objects(self, kind: Kind, keys: Sequence[str]) -> Page:
        """The same as whole objects of the web API."""
        return self.query(kind, {_KEYS[kind]: ",".join(keys), "limit": BATCH_SIZE, **_trash(kind)})

    def query(self, kind: Kind, parameters: Mapping[str, str | int], path: str = "") -> Page:
        """Ask for objects with the parameters of the web API.

        Args:
            kind: What the answer contains
            parameters: For example `q`, `sort`, `start` and `limit`
            path: Another place than all objects of this kind, for example `collections/ABCD2345/items/top`
        """
        response = self._get(f"{self.library.path}/{path or _PATHS[kind]}", {"format": "json", **parameters})
        found = response.json()
        objects = found if isinstance(found, list) else [found]
        return Page(
            total=int(response.headers.get("Total-Results", len(objects))),
            version=int(response.headers.get("Last-Modified-Version", 0)),
            objects=objects,
        )

    def query_all(self, kind: Kind, parameters: Mapping[str, str | int], path: str = "") -> Page:
        """All pages of a query as one."""
        objects: list[Data] = []
        while True:
            page = self.query(kind, {**parameters, "start": len(objects), "limit": PAGE_SIZE}, path)
            objects += page.objects
            if not page.objects or len(objects) >= page.total:
                return Page(len(objects), page.version, objects)

    def query_keys(self, parameters: Mapping[str, str | int], path: str = "") -> list[str]:
        """The keys of all items that a query finds."""
        response = self._get(f"{self.library.path}/{path or 'items'}", {**parameters, "format": "keys"})
        return response.text.split()

    def deletions(self, since: int) -> tuple[dict[str, list[str]], int]:
        """What was deleted, by `collections`, `searches`, `items`, `tags` and `settings`, and the version of the library."""
        found = self._try(lambda: self._zotero.deleted(since=since))
        return (dict(found) if isinstance(found, dict) else {}), self._version()

    def settings(self, since: int) -> tuple[dict[str, Json], int]:
        """Settings of the library that have changed, for example the colors of tags, and the version of the library."""
        found = self._try(lambda: self._zotero.settings(since=since, limit=None))
        return (dict(found) if isinstance(found, dict) else {}), self._version()

    # Writing

    def write(self, kind: Kind, objects: Sequence[Mapping[str, Json]], version: int | None = None) -> Written:
        """Create or change up to 50 objects. Properties that are missing in an existing object stay as they are.

        Args:
            kind: Items or collections
            objects: With `version`, that of the object that the change is based on, 0 for a new one
            version: The version of the library that all changes are based on

        Raises:
            LibraryChanged: If the library has another version. Nothing is written
        """
        create = self._zotero.create_items if kind is Kind.ITEM else self._zotero.create_collections
        answer = self._try(lambda: create([dict(each) for each in objects], last_modified=version), repeat=False)
        return Written(
            version=self._version(),
            saved={int(place): data_of(each) for place, each in _object(answer.get("successful")).items()},
            unchanged=frozenset(int(place) for place in _object(answer.get("unchanged"))),
            failed={
                int(place): (int(str(_object(each).get("code", 0))), str(_object(each).get("message", "")))
                for place, each in _object(answer.get("failed")).items()
            },
        )

    def delete(self, kind: Kind, keys: Sequence[str], version: int) -> int:
        """Delete up to 50 objects with everything below them.

        Returns:
            The new version of the library

        Raises:
            LibraryChanged: If the library has another version. Nothing is deleted
        """
        delete = self._zotero.delete_item if kind is Kind.ITEM else self._zotero.delete_collection
        self._try(
            lambda: delete([{"key": key, "version": version} for key in keys], last_modified=version), repeat=False
        )
        return self._version()

    # Files

    def download(self, key: str, target: Path) -> Download:
        """Write the file of an attachment to a path.

        Raises:
            NotFound: If Zotero's storage does not have it
        """

        def run() -> Download:
            self._zotero._check_backoff()
            with self._client.stream(
                "GET",
                f"{self._zotero.endpoint}/{self.library.path}/items/{key}/file",
                headers=self._zotero.default_headers(),
            ) as response:
                _check(response)
                with target.open("wb") as file:
                    for part in response.iter_bytes():
                        file.write(part)
                answers = [*response.history, response]
                return Download(any(each.headers.get("Zotero-File-Compressed") == "Yes" for each in answers))

        return self._try(run)

    def upload(self, key: str, source: Path, name: str, mtime: int, old_md5: str) -> None:
        """Upload the file of an attachment that Zotero has already.

        Args:
            key: Key of the attachment
            source: The file
            name: Its name in Zotero
            mtime: Time of its last change, in milliseconds
            old_md5: The file that Zotero has, or empty if there is none

        Raises:
            LibraryChanged: If Zotero has another file
        """
        with tempfile.TemporaryDirectory() as directory:
            # Pyzotero takes the name and the time from the file
            copy = Path(directory) / name
            shutil.copyfile(source, copy)
            os.utime(copy, ns=(mtime * 1_000_000, mtime * 1_000_000))
            entry = {"key": key, "filename": name, **({"md5": old_md5} if old_md5 else {})}
            self._try(lambda: self._zotero.upload_attachments([entry], basedir=directory), repeat=False)

    # Requests

    def _get(self, path: str, parameters: Mapping[str, str | int]) -> httpx2.Response:
        """Ask for something that Pyzotero has no method for, or only one that loses the headers."""

        def run() -> httpx2.Response:
            self._zotero._check_backoff()
            response = self._client.get(
                f"{self._zotero.endpoint}/{path}", params=dict(parameters), headers=self._zotero.default_headers()
            )
            _check(response)
            wait = response.headers.get("Backoff", "")
            if wait.isdecimal():
                self._zotero._set_backoff(wait)
            return response

        return self._try(run)

    def _get_json(self, path: str) -> Data:
        return _object(self._get(path, {}).json())

    def _version(self) -> int:
        """The version of the library in the last answer that Pyzotero has received."""
        response = self._zotero.request
        return int(response.headers.get("Last-Modified-Version", 0)) if response is not None else 0

    def _try[T](self, run: Callable[[], T], *, repeat: bool = True) -> T:
        """Send a request, and translate errors.

        Args:
            run: Sends it
            repeat: Whether to try again if Zotero has a problem. Not for writing, since it may have been successful
        """
        for attempt in range(1, ATTEMPTS + 1):
            try:
                return run()
            except zotero_errors.UserNotAuthorisedError as error:
                raise AccessDenied(
                    "Zotero refuses the access. The key may be missing or wrong, or not allow this"
                ) from error
            except zotero_errors.ResourceNotFoundError as error:
                raise NotFound("Zotero does not know this") from error
            except zotero_errors.PreConditionFailedError as error:
                raise LibraryChanged("The library has changed in Zotero") from error
            except zotero_errors.RequestEntityTooLargeError as error:
                raise Refused("The storage of the library in Zotero is full, or the content is too large") from error
            except zotero_errors.UnsupportedParamsError as error:
                raise Refused("Zotero does not understand the request") from error
            except (zotero_errors.PyZoteroError, httpx2.HTTPError, ValueError) as error:
                if repeat and attempt < ATTEMPTS:
                    time.sleep(attempt)
                    continue
                raise Unavailable("Zotero cannot be reached at the moment") from error
        raise AssertionError("The last attempt returns or raises")


def libraries_of_key(api_key: str, *, endpoint: str = ENDPOINT, client: httpx2.Client | None = None) -> KeyLibraries:
    """All libraries that can be read with a key, also public groups of its owner to which the key gives no right.

    Args:
        api_key: The key
        endpoint: See `Remote`
        client: See `Remote`

    Raises:
        AccessDenied: If the key does not exist
    """
    # Neither request needs a library
    remote = Remote(LibraryId("user", 0), api_key, endpoint=endpoint, client=client)
    try:
        key = remote._get_json("keys/current")
        user_id, username = key.get("userID"), str(key.get("username", ""))
        rights = _object(key.get("access"))
        found = []
        own = _object(rights.get("user"))
        if own.get("library") is True:
            page = remote._get(f"users/{user_id}/items", {"limit": 1, "format": "json"})
            total = page.headers.get("Total-Results", "")
            library = LibraryId("user", int(str(user_id)))
            count = int(total) if total.isdecimal() else None
            found.append(ReachedLibrary(library, username, False, count, own.get("write") is True))
        groups: list[Json] = []
        while True:
            answer = remote._get(f"users/{user_id}/groups", {"start": len(groups), "limit": PAGE_SIZE})
            part = _list(answer.json())
            groups += part
            if len(part) < PAGE_SIZE:
                break
    finally:
        remote.close()
    reached = [_reached(_object(group), rights, user_id) for group in groups]
    return KeyLibraries(
        username, int(str(user_id)), found + sorted(filter(None, reached), key=lambda each: each.name.casefold())
    )


def _reached(entry: Data, rights: Data, user_id: Json) -> ReachedLibrary | None:
    """A group as the key can use it, or None if the key cannot read it."""
    group = _object(entry.get("data"))
    number = int(str(entry.get("id")))
    own = _group_rights(rights, number)
    is_public = str(group.get("type", "Private")).startswith("Public")
    if own.get("library") is not True and not (is_public and group.get("libraryReading") == "all"):
        return None
    items = _object(entry.get("meta")).get("numItems")
    return ReachedLibrary(
        LibraryId("group", number),
        str(group.get("name", "")),
        is_public,
        items if isinstance(items, int) else None,
        own.get("write") is True and _may_edit(group, user_id, "libraryEditing"),
    )


def _group_rights(rights: Data, number: int) -> Data:
    """What a key allows in a group. Zotero gives rights to single groups, and to all of them.

    Either can give a right. If one is assumed wrongly, Zotero still refuses the change.
    """
    groups = _object(rights.get("groups"))
    single, every = (_object(groups.get(name)) for name in (str(number), "all"))
    return {right: single.get(right) is True or every.get(right) is True for right in single.keys() | every.keys()}


def _may_edit(group: Data, user_id: Json, rule: str) -> bool:
    """Whether the settings of a group let a user edit. The rule is `libraryEditing` or `fileEditing`."""
    staff = [group.get("owner"), *_list(group.get("admins"))]
    return user_id in ([*staff, *_list(group.get("members"))] if group.get(rule) == "members" else staff)


def _check(response: httpx2.Response) -> None:
    """Raise the errors of Pyzotero for a response that it has not sent."""
    if response.status_code == 429:
        wait = response.headers.get("Retry-After", "")
        time.sleep(min(float(wait), 60) if wait.isdecimal() else 5)
        raise zotero_errors.TooManyRequestsError
    if not response.is_success:
        raise zotero_errors.ERROR_CODES.get(response.status_code, zotero_errors.HTTPError)


def _trash(kind: Kind) -> dict[str, int]:
    """Items in the trash are left out otherwise."""
    return {"includeTrashed": 1} if kind is Kind.ITEM else {}


def authorship_of(entry: Data) -> Authorship:
    """Who has created and changed an item.

    Zotero tells it only in groups, and names the last editor only if it is not the creator. The library of a user is
    changed only by this user.

    Args:
        entry: The whole object of the web API, see `Page`
    """
    meta, library = _object(entry.get("meta")), _object(entry.get("library"))
    if library.get("type") == "user":
        return Authorship(_author(library))
    return Authorship(_author(_object(meta.get("createdByUser"))), _author(_object(meta.get("lastModifiedByUser"))))


def _author(user: Data) -> Author | None:
    number = user.get("id")
    if not isinstance(number, int):
        return None
    address = str(_object(_object(user.get("links")).get("alternate")).get("href", ""))
    # Those who have entered no name have an empty one
    name = str(user.get("name") or user.get("username") or "")
    return Author(number, name, address if address.startswith("https://") else "")


def data_of(entry: Json) -> Data:
    """The part `data` of a whole object of the web API, with the version."""
    found = _object(entry)
    return {**_object(found.get("data")), "version": found.get("version")}


def _object(value: Json) -> Data:
    """An object, also if the server has written an empty one as a list."""
    return value if isinstance(value, dict) else {}


def _list(value: Json) -> list[Json]:
    return value if isinstance(value, list) else []


def md5_of(path: Path) -> str:
    """The checksum by which Zotero recognizes files."""
    with path.open("rb") as file:
        return hashlib.file_digest(file, "md5").hexdigest()


def md5_in_archive(path: Path, name: str) -> str | None:
    """The checksum of a file in a ZIP archive, or None if it is not there. For web pages, Zotero gives that of the page."""
    try:
        with zipfile.ZipFile(path) as archive, archive.open(name) as file:
            digest = hashlib.md5(usedforsecurity=False)
            while part := file.read(1 << 20):
                digest.update(part)
            return digest.hexdigest()
    except (KeyError, zipfile.BadZipFile):
        return None
