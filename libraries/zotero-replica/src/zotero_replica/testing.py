"""A small Zotero server in memory, for tests of this library and of applications that use it.

It is a real HTTP server on this computer, so that all requests are sent as to Zotero. Its rules for versions, conflicts,
partial changes and files follow the source code of Zotero's server, https://github.com/zotero/dataserver.
"""

import hashlib
import hmac
import html
import json
import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import TracebackType
from typing import Self
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

from .model import Data, Json, new_key, now
from .oauth import App, signature

_KINDS = {"items": "itemKey", "collections": "collectionKey", "searches": "searchKey"}
_SORT = {"dateModified": "dateModified", "title": "title", "date": "date", "itemType": "itemType"}


@dataclass
class _Visit:
    """A request of an application that the user has to approve."""

    callback: str
    secret: str
    verifier: str = ""
    """Empty until the user has approved it"""
    is_identity: bool = False


@dataclass
class FakeLibrary:
    """One library. Change it through the methods, which count versions."""

    path: str = "users/1"
    version: int = 0
    objects: dict[str, dict[str, Data]] = field(default_factory=lambda: {kind: {} for kind in _KINDS})
    deleted: dict[tuple[str, str], int] = field(default_factory=dict)
    settings: Data = field(default_factory=dict)
    files: dict[str, bytes] = field(default_factory=dict)
    """By the keys of the attachments"""
    archives: set[str] = field(default_factory=set)
    """Attachments whose file is a ZIP archive with a web page"""
    author: tuple[int, str] = (1, "ann")
    """Number and name of the user who uses the methods"""
    authorships: dict[str, tuple[tuple[int, str], tuple[int, str]]] = field(default_factory=dict)
    """Who has created and last changed the items, by their keys"""

    def put(self, kind: str, data: Data) -> str:
        """Create or replace an object like another client, and return its key."""
        self.version += 1
        key = str(data.get("key") or new_key())
        defaults: Data = (
            {"dateAdded": now(), "dateModified": now(), "tags": [], "relations": {}} if kind == "items" else {}
        )
        if kind == "items" and "parentItem" not in data:
            defaults["collections"] = []
        self.objects[kind][key] = {**defaults, **data, "key": key, "version": self.version}
        self.note_author(kind, key, self.author)
        self.deleted.pop((kind, key), None)
        return key

    def note_author(self, kind: str, key: str, author: tuple[int, str]) -> None:
        """Somebody has created or changed an object."""
        if kind == "items":
            self.authorships[key] = (self.authorships.get(key, (author, author))[0], author)

    def change(self, key: str, changes: Data, kind: str = "items") -> None:
        """Change some properties like another client."""
        self.put(kind, {**self.objects[kind][key], **changes})

    def delete(self, kind: str, key: str) -> None:
        """Delete an object with everything below it."""
        self.version += 1
        self._delete(kind, key)

    def _delete(self, kind: str, key: str) -> None:
        if self.objects[kind].pop(key, None) is None:
            return
        self.deleted[kind, key] = self.version
        self.authorships.pop(key, None)
        above = "parentCollection" if kind == "collections" else "parentItem"
        for child in [child for child, data in self.objects[kind].items() if data.get(above) == key]:
            self._delete(kind, child)
        if kind == "collections":
            for item in self.objects["items"].values():
                own = item.get("collections")
                if isinstance(own, list) and key in own:
                    item["collections"] = [each for each in own if each != key]
        self.files.pop(key, None)

    def attach(
        self, content: bytes, name: str, parent: str | None = None, content_type: str = "application/pdf"
    ) -> str:
        """Add an attachment with a file, and return its key."""
        data: Data = {
            "itemType": "attachment",
            "linkMode": "imported_file",
            "title": name,
            "filename": name,
            "contentType": content_type,
            "md5": hashlib.md5(content, usedforsecurity=False).hexdigest(),
            "mtime": 1_700_000_000_000,
        }
        if parent:
            data["parentItem"] = parent
        key = self.put("items", data)
        self.files[key] = content
        return key


class FakeZotero:
    """The server. Use it as a context manager."""

    def __init__(self, *paths: str, key: str = "secret-key"):
        """
        Args:
            paths: The libraries, for example `groups/7`. By default `users/1`, which belongs to the key
            key: The key that exists at the beginning
        """
        self.key = key
        """Change it, and the old one does not exist any more"""
        self.new_keys: dict[str, Data] = {}
        """Keys that applications have got with OAuth, with the rights that they have asked for"""
        self.app = App("client-key", "client-secret")
        """The only application that is registered"""
        self.user_id = 1
        """The user who is signed in on the web site, and for whom it creates keys. Other users than 1 reach no library"""
        self.username = "ann"
        self.visits: dict[str, _Visit] = {}
        self.libraries = {path: FakeLibrary(path) for path in paths or ("users/1",)}
        self.lock = threading.RLock()
        self.requests: list[tuple[str, str]] = []
        """Methods and paths of all requests"""
        self.can_write = True
        """Whether the key allows changes"""
        self.public = False
        """Whether everybody can read without a key"""
        self.group: Data = {"name": "Group", "owner": 1, "libraryEditing": "members", "fileEditing": "members"}
        """Properties of all groups. The key belongs to the user 1"""
        self.groups: dict[str, Data] = {}
        """Properties in which single groups differ, by their paths, for example `{"groups/7": {"name": "Books"}}`"""
        self.group_rights: Data | None = None
        """What the key allows in groups, as Zotero writes it. None: the same in all as in the library of the user"""
        self.before: Callable[[str, str], None] = lambda method, path: None
        """Called before each request, for example to change something at a certain moment"""
        self.failures: list[int] = []
        """Status with which the next requests fail"""
        self._uploads: dict[str, tuple[str, str, bytes, Data]] = {}
        handler = type("Handler", (_Handler,), {"zotero": self})
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self._server.daemon_threads = True

    @property
    def endpoint(self) -> str:
        """The address of the API, and of the web site with the pages for OAuth."""
        return f"http://127.0.0.1:{self._server.server_port}"

    @property
    def library(self) -> FakeLibrary:
        """The first library."""
        return next(iter(self.libraries.values()))

    def __enter__(self) -> Self:
        threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        self._server.shutdown()
        self._server.server_close()


class _Problem(Exception):
    def __init__(self, status: int, message: str = ""):
        super().__init__(message)
        self.status = status
        self.message = message


class _Handler(BaseHTTPRequestHandler):
    """Answers requests."""

    zotero: FakeZotero
    protocol_version = "HTTP/1.1"
    # Send headers and content together, which is much faster
    wbufsize = -1
    disable_nagle_algorithm = True

    def log_message(self, format: str, *args: object) -> None:
        """Tests need no log."""

    def do_GET(self) -> None:
        self._handle()

    do_POST = do_DELETE = do_GET

    def _handle(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        address = urlsplit(self.path)
        path = unquote(address.path).strip("/")
        query = {name: values[-1] for name, values in parse_qs(address.query).items()}
        zotero = self.zotero
        zotero.before(self.command, path)
        with zotero.lock:
            zotero.requests.append((self.command, path))
            try:
                if zotero.failures:
                    raise _Problem(zotero.failures.pop(0))
                self._route(path.split("/"), query, body)
            except _Problem as problem:
                self._send(problem.status, problem.message.encode(), {}, "text/plain")

    def _send(
        self, status: int, content: bytes = b"", headers: dict[str, str] | None = None, kind: str = "application/json"
    ) -> None:
        self.send_response(status)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _json(self, value: Json, headers: dict[str, str] | None = None) -> None:
        self._send(200, json.dumps(value).encode(), headers)

    def _route(self, path: list[str], query: dict[str, str], body: bytes) -> None:
        zotero = self.zotero
        if path == ["upload"]:
            return self._receive_file(body)
        if path[0] == "oauth":
            return self._oauth(path[-1], query)
        key = self.headers.get("Zotero-API-Key") or self.headers.get("Authorization", "").removeprefix("Bearer ")
        if key and key != zotero.key and key not in zotero.new_keys:
            raise _Problem(403, "Invalid key")
        if path == ["keys", "current"]:
            if not key:
                raise _Problem(403)
            if self.command == "DELETE":
                zotero.new_keys.pop(key, None)
                if key == zotero.key:
                    zotero.key = ""
                return self._send(204)
            if key in zotero.new_keys:
                return self._json(zotero.new_keys[key])
            rights: Data = {"library": True, "files": True, "notes": True, "write": zotero.can_write}
            groups: Data = zotero.group_rights if zotero.group_rights is not None else {"all": dict(rights)}
            return self._json(
                {"userID": zotero.user_id, "username": zotero.username, "access": {"user": rights, "groups": groups}}
            )
        if path[0] == "users" and path[2:] == ["groups"]:
            if not key:
                raise _Problem(403)
            if path[1] != "1":
                return self._json([])
            start, limit = int(query.get("start", 0)), int(query.get("limit", 25))
            groups_there = [each for each in zotero.libraries if each.startswith("groups/")]
            return self._json([self._group(each) for each in groups_there[start : start + limit]])
        library = zotero.libraries.get("/".join(path[:2]))
        if library is None or (key in zotero.new_keys and zotero.new_keys[key]["userID"] != 1):
            raise _Problem(404, "Not found")
        rest = path[2:]
        if not rest:
            return self._json(self._group(library.path))
        if not key and not (zotero.public and self.command == "GET"):
            raise _Problem(403, "Forbidden")
        if self.command != "GET" and not zotero.can_write:
            raise _Problem(403, "Write access denied")
        if rest[-1] == "file":
            return self._file(library, rest[1], body)
        if self.command == "GET":
            return self._read(library, rest, query)
        return self._write(library, rest[0], query, body)

    # The web site

    def _oauth(self, step: str, query: dict[str, str]) -> None:
        zotero = self.zotero
        if step == "authorize":
            visit = zotero.visits.get(query.get("oauth_token", ""))
            if visit is None:
                raise _Problem(404, "This request does not exist")
            if query.pop("save", "") != "1":
                # The page that the user sees. Tests click on the link
                link = f"authorize?{urlencode({**query, 'save': '1'})}"
                page = f'<title>Zotero</title><a id="save" href="{html.escape(link)}">Save Key</a>'
                return self._send(200, page.encode(), {}, "text/html")
            visit.verifier = secrets.token_hex(8)
            visit.is_identity = query.get("identity") == "1"
            if not visit.is_identity:
                own: Data = {
                    "library": query.get("library_access") == "1",
                    "files": query.get("library_access") == "1",
                    "notes": query.get("notes_access") == "1",
                    "write": query.get("write_access") == "1",
                }
                groups = query.get("all_groups", "none")
                every: Data = {"library": True, "write": groups == "write"}
                access: Data = {"user": own, "groups": {"all": every} if groups != "none" else {}}
                zotero.new_keys[visit.secret] = {
                    "userID": zotero.user_id,
                    "username": zotero.username,
                    "access": access,
                }
            answer = urlencode({"oauth_token": query["oauth_token"], "oauth_verifier": visit.verifier})
            return self._send(302, b"", {"Location": f"{visit.callback}?{answer}"})
        header = self.headers.get("Authorization", "").removeprefix("OAuth ")
        entries = (each.partition("=") for each in header.split(", "))
        sent = {unquote(name): unquote(value.strip('"')) for name, _, value in entries}
        if sent.get("oauth_consumer_key") != zotero.app.key:
            raise _Problem(401, "oauth_problem=consumer_key_unknown")
        visit = zotero.visits.get(sent.get("oauth_token", ""))
        expected = signature(
            self.command,
            f"{zotero.endpoint}/oauth/{step}",
            {name: value for name, value in sent.items() if name != "oauth_signature"},
            zotero.app.secret,
            visit.secret if visit else "",
        )
        if not hmac.compare_digest(expected, sent.get("oauth_signature", "")):
            raise _Problem(401, "oauth_problem=signature_invalid")
        if step == "request":
            token, visit = secrets.token_hex(10), _Visit(sent["oauth_callback"], secrets.token_hex(12))
            zotero.visits[token] = visit
            return self._form(oauth_token=token, oauth_token_secret=visit.secret, oauth_callback_confirmed="true")
        if step != "access" or visit is None or not visit.verifier or sent.get("oauth_verifier") != visit.verifier:
            raise _Problem(401, "oauth_problem=verifier_invalid")
        del zotero.visits[sent["oauth_token"]]
        # Zotero's documentation does not say what the secret is if no key was created
        key = {} if visit.is_identity else {"oauth_token": visit.secret, "oauth_token_secret": visit.secret}
        self._form(**key, userID=str(zotero.user_id), username=zotero.username)

    def _form(self, **values: str) -> None:
        self._send(200, urlencode(values).encode(), {}, "application/x-www-form-urlencoded")

    # Reading

    def _group(self, path: str) -> Data:
        zotero = self.zotero
        return {
            "id": int(path.partition("/")[2]),
            "meta": {"numItems": len(zotero.libraries[path].objects["items"])},
            "data": {"type": "Private", "libraryReading": "members", **zotero.group, **zotero.groups.get(path, {})},
        }

    def _read(self, library: FakeLibrary, path: list[str], query: dict[str, str]) -> None:
        version = {"Last-Modified-Version": str(library.version)}
        since = int(query.get("since", 0))
        if path == ["settings"]:
            return self._json(library.settings, version)
        if path == ["deleted"]:
            gone: Data = {
                kind: [key for (other, key), at in library.deleted.items() if other == kind and at > since]
                for kind in _KINDS
            }
            return self._json({**gone, "tags": [], "settings": []}, version)
        found = [data for data in self._select(library, path, query) if _number(data["version"]) > since]
        kind = "collections" if path == ["collections"] or path[0] == "collections" and len(path) == 2 else path[0]
        if path[0] == "collections" and len(path) > 2:
            kind = "items"
        output = query.get("format", "json")
        if output == "versions":
            return self._json({str(data["key"]): data["version"] for data in found}, version)
        if output == "keys":
            return self._send(200, "\n".join(str(data["key"]) for data in found).encode(), version, "text/plain")
        start, limit = int(query.get("start", 0)), min(100, int(query.get("limit", 25)))
        shown: list[Json] = [self._entry(library, kind, data) for data in found[start : start + limit]]
        if len(path) == 2 and path[1] not in ("top", "trash"):
            if not shown:
                raise _Problem(404, "Not found")
            return self._json(shown[0], version)
        return self._json(shown, {**version, "Total-Results": str(len(found))})

    @staticmethod
    def _entry(library: FakeLibrary, kind: str, data: Data) -> Data:
        meta: Data = {}
        if kind == "collections":
            meta["numItems"] = sum(
                data["key"] in _entries(item.get("collections")) and not item.get("deleted")
                for item in library.objects["items"].values()
            )
        elif kind == "items":
            children = [each for each in library.objects["items"].values() if each.get("parentItem") == data["key"]]
            meta["numChildren"] = sum(not each.get("deleted") for each in children)
            if library.path.startswith("groups/"):
                creator, editor = library.authorships[str(data["key"])]
                meta["createdByUser"] = _user(creator)
                if editor != creator:
                    meta["lastModifiedByUser"] = _user(editor)
        return {
            "key": data["key"],
            "version": data["version"],
            "library": _user((1, "ann"), "user") if library.path.startswith("users/") else {"type": "group"},
            "links": {},
            "meta": meta,
            "data": dict(data),
        }

    def _select(self, library: FakeLibrary, path: list[str], query: dict[str, str]) -> list[Data]:
        """The objects that an address stands for, sorted."""
        kind = path[0]
        if kind == "collections" and len(path) > 2:
            items = [item for item in library.objects["items"].values() if path[1] in _entries(item.get("collections"))]
            return self._sort(self._filter([item for item in items if not item.get("deleted")], query), query)
        objects = list(library.objects[kind].values())
        if query.get(_KINDS[kind]):
            keys = query[_KINDS[kind]].split(",")
            objects = [each for each in objects if each["key"] in keys]
        if kind != "items":
            return [each for each in objects if len(path) == 1 or each["key"] == path[1]]
        if path[-1] == "children":
            return [each for each in objects if each.get("parentItem") == path[1] and not each.get("deleted")]
        if path[-1] == "trash":
            return self._sort(self._filter([each for each in objects if each.get("deleted")], query), query)
        if len(path) == 2 and path[1] != "top":
            return [each for each in objects if each["key"] == path[1]]
        if query.get("includeTrashed") != "1":
            objects = [each for each in objects if not each.get("deleted")]
        if path[-1] == "top":
            objects = [each for each in objects if not each.get("parentItem")]
        return self._sort(self._filter(objects, query), query)

    @staticmethod
    def _filter(items: list[Data], query: dict[str, str]) -> list[Data]:
        if kind := query.get("itemType"):
            wanted = {each.strip() for each in kind.removeprefix("-").split("||")}
            items = [each for each in items if (each["itemType"] in wanted) != kind.startswith("-")]
        if searched := query.get("tag"):
            tags = {str(each["key"]): [_tag(entry) for entry in _entries(each.get("tags"))] for each in items}
            tag = searched.removeprefix("-")
            items = [each for each in items if (tag in tags[str(each["key"])]) != searched.startswith("-")]
        for word in query.get("q", "").lower().split():
            items = [each for each in items if word in _searched(each)]
        return items

    @staticmethod
    def _sort(items: list[Data], query: dict[str, str]) -> list[Data]:
        name = _SORT.get(query.get("sort", ""), "")

        def text(item: Data) -> str:
            if name:
                return str(item.get(name, "")).lower()
            creators = _entries(item.get("creators"))
            first = creators[0] if creators else {}
            return str(first.get("lastName") or first.get("name") or "").lower() if isinstance(first, dict) else ""

        return sorted(items, key=text, reverse=query.get("direction") == "desc")

    # Writing

    def _write(self, library: FakeLibrary, kind: str, query: dict[str, str], body: bytes) -> None:
        stated = self.headers.get("If-Unmodified-Since-Version")
        if stated is not None and int(stated) < library.version:
            raise _Problem(412, "Library has been modified")
        if self.command == "DELETE":
            library.version += 1
            for key in query[_KINDS[kind]].split(","):
                library._delete(kind, key)
            return self._send(204, headers={"Last-Modified-Version": str(library.version)})
        objects = json.loads(body)
        if len(objects) > 50:
            raise _Problem(413, "Too many objects")
        saved: Data = {}
        unchanged: Data = {}
        failed: Data = {}
        for place, change in enumerate(objects):
            key = change.get("key") or new_key()
            try:
                before = library.objects[kind].get(key)
                after = _changed(library, kind, key, before, change)
            except _Problem as problem:
                failed[str(place)] = {"key": key, "code": problem.status, "message": problem.message}
                continue
            # Each object is a transaction, which counts also if it changes nothing
            library.version += 1
            if before == after:
                unchanged[str(place)] = key
                continue
            after["version"] = library.version
            library.objects[kind][key] = after
            library.note_author(kind, key, (self.zotero.user_id, self.zotero.username))
            library.deleted.pop((kind, key), None)
            saved[str(place)] = self._entry(library, kind, after)
        success: Data = {place: _data_key(entry) for place, entry in saved.items()}
        self._json(
            {"successful": saved, "success": success, "unchanged": unchanged, "failed": failed},
            {"Last-Modified-Version": str(library.version)},
        )

    # Files

    def _file(self, library: FakeLibrary, key: str, body: bytes) -> None:
        item = library.objects["items"].get(key)
        if item is None:
            raise _Problem(404, "Not found")
        if self.command == "GET":
            if key not in library.files:
                raise _Problem(404, "Not found")
            headers = {"Zotero-File-Compressed": "Yes" if key in library.archives else "No"}
            return self._send(200, library.files[key], headers, "application/octet-stream")
        form = {name: values[-1] for name, values in parse_qs(body.decode()).items()}
        old = item.get("md5")
        if old and self.headers.get("If-Match") != old or not old and self.headers.get("If-None-Match") != "*":
            raise _Problem(412, "The file has changed")
        if "upload" in form:
            _, _, content, info = self.zotero._uploads.pop(form["upload"])
            library.files[key] = content
            library.change(key, info)
            return self._send(204, headers={"Last-Modified-Version": str(library.version)})
        info = {"md5": form["md5"], "mtime": int(form["mtime"]), "filename": form["filename"]}
        upload = new_key()
        self.zotero._uploads[upload] = (library.path, key, b"", info)
        parameters: Data = {"key": upload, "acl": "private"}
        return self._json({"url": f"{self.zotero.endpoint}/upload", "params": parameters, "uploadKey": upload})

    def _receive_file(self, body: bytes) -> None:
        boundary = self.headers["Content-Type"].partition("boundary=")[2].encode()
        parts = {}
        for part in body.split(b"--" + boundary)[1:-1]:
            head, _, content = part.partition(b"\r\n\r\n")
            parts[head.partition(b'name="')[2].partition(b'"')[0].decode()] = content.removesuffix(b"\r\n")
        path, key, _, info = self.zotero._uploads[parts["key"].decode()]
        if hashlib.md5(parts["file"], usedforsecurity=False).hexdigest() != info["md5"]:
            raise _Problem(400, "Wrong checksum")
        self.zotero._uploads[parts["key"].decode()] = (path, key, parts["file"], info)
        self._send(201)


def _changed(library: FakeLibrary, kind: str, key: str, before: Data | None, change: Data) -> Data:
    """An object after a partial change."""
    version = change.get("version")
    if version and before is None:
        raise _Problem(404, f"{kind} {key} does not exist")
    if before is not None and version is not None and _number(version) < _number(before["version"]):
        raise _Problem(412, f"{kind} {key} has been modified")
    above = change.get("parentCollection" if kind == "collections" else "parentItem")
    if above and above not in library.objects[kind]:
        raise _Problem(409, f"Parent {above} not found")
    for collection in _entries(change.get("collections")):
        if collection not in library.objects["collections"]:
            raise _Problem(409, f"Collection {collection} not found")
    if change.get("title") == "refuse this":
        raise _Problem(400, "Not this title")
    if kind == "items" and not (before or change).get("itemType"):
        raise _Problem(400, "'itemType' property not provided")
    for name in ("deleted", "inPublications"):
        if name in change and change[name] not in (True, False):
            raise _Problem(400, f"'{name}' must be a boolean")
    if before is None:
        base: Data = {"dateAdded": now(), "tags": [], "relations": {}} if kind == "items" else {}
    else:
        base = {**before, "version": 0}
    after = {**base, **change, "key": key}
    # Zotero leaves out what is empty here
    for name in ("deleted", "parentItem", "inPublications"):
        if not after.get(name):
            after.pop(name, None)
    if kind == "items":
        after.setdefault("dateModified", now())
        if not after.get("parentItem"):
            after.setdefault("collections", [])
    else:
        after.setdefault("relations", {})
    if before and {**after, "version": 0} == {**before, "version": 0}:
        return before
    return after


def _searched(item: Data) -> str:
    """What the quick search of Zotero looks at: title, names and year."""
    names = [value for each in _entries(item.get("creators")) if isinstance(each, dict) for value in each.values()]
    return " ".join(str(value) for value in [item.get("title", ""), item.get("date", ""), *names]).lower()


def _tag(entry: Json) -> Json:
    return entry.get("tag") if isinstance(entry, dict) else None


def _data_key(entry: Json) -> Json:
    return entry.get("key") if isinstance(entry, dict) else None


def _entries(value: Json) -> list[Json]:
    return value if isinstance(value, list) else []


def _number(value: Json) -> int:
    return value if isinstance(value, int) else 0


def _user(author: tuple[int, str], kind: str = "") -> Data:
    """A user as the web API describes them."""
    number, name = author
    links: Data = {
        "alternate": {"href": f"https://www.zotero.org/{name.lower().replace(' ', '_')}", "type": "text/html"}
    }
    return {"id": number, "name": name, "links": links, **({"type": kind} if kind else {"username": name})}
