"""Checks adding and changing text files against the real Zotero, in a group made for tests.

Run in the root of the Bibliograph repository:  uv run python plugins/zotero/tests/real_zotero_files.py
Needs BG_ZOTERO_GROUP (address or number) and BG_ZOTERO_API_KEY. Never prints the key. Changes and deletes only what it has
created itself. With --fake it runs against the simulated server instead.

Zotero sends files from files.zotero.net. With --no-download, nothing is fetched from there, and only the checksums that Zotero
reports are compared.
"""

import hashlib
import logging
import os
import sys
import tempfile
import time
import traceback
from contextlib import ExitStack
from pathlib import Path
from typing import Any

sys.path[:0] = ["server", "libraries/zotero-replica/src"]
logging.disable(logging.CRITICAL)

from bibliograph.access import Right
from bibliograph.testing import RunningApp, make_app
from fastapi.testclient import TestClient
from zotero_replica import Kind, LibraryId, Remote
from zotero_replica.testing import FakeZotero

type Json = dict[str, Any]

TITLE = "Bibliograph test: book with text files"
API = "/api/v1/plugins"
DOWNLOAD = "--no-download" not in sys.argv
failures = 0


def check(name: str, ok: object, detail: object = "") -> None:
    global failures
    failures += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}{f': {detail}' if detail != '' else ''}", flush=True)


def main(stack: ExitStack) -> None:
    fake = None
    if "--fake" in sys.argv:
        fake = stack.enter_context(FakeZotero("groups/7"))
        group, key, endpoint = "groups/7", fake.key, fake.endpoint
    else:
        group = os.environ["BG_ZOTERO_GROUP"].strip()
        key, endpoint = os.environ["BG_ZOTERO_API_KEY"].strip(), "https://api.zotero.org"
    library = LibraryId.parse(f"groups/{group}" if group.isdecimal() else group)
    remote = Remote(library, key, endpoint=endpoint)
    access = remote.access()
    if library.kind != "group" or not access.can_write_files:
        sys.exit("Stop: this must be a group in which the key can write files")

    directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
    app = make_app(directory / "data", "access_admin", "folders", "search", "zotero")
    running = RunningApp(app, stack.enter_context(TestClient(app)))
    admin = running.login("admin")
    if fake:
        admin.put(f"{API}/access_admin/plugin-settings/zotero", json={"endpoint": endpoint}).raise_for_status()
    project = running.core.access.add_project("direct").id
    for mode in ("direct", "copy"):
        running.core.libraries.add(mode, mode, "zotero")
        running.core.access.set_library(project, mode)
    ann = running.add_user("ann", "direct", Right.EDIT)
    for mode in ("direct", "copy"):
        settings = {"address": library.path, "api_key": key, "mode": mode, "files": "on_demand"}
        response = admin.put(f"{API}/access_admin/library-settings/{mode}/zotero", json=settings)
        assert response.status_code == 204, response.json().get("message")

    def items(mode: str) -> str:
        return f"{API}/references/libraries/{mode}/items"

    def read(mode: str, file: str) -> tuple[bytes, str]:
        response = ann.get(f"{items(mode)}/{file}/file")
        assert response.status_code == 200, response.text
        return response.content, response.headers["etag"].strip('"')

    def write(mode: str, file: str, content: bytes, seen: str) -> int:
        response = ann.put(f"{items(mode)}/{file}/file", params={"seen": seen}, content=content)
        if response.status_code not in (200, 409):
            print("    ", response.status_code, response.text[:300])
        return int(response.status_code)

    def md5(content: bytes) -> str:
        return hashlib.md5(content, usedforsecurity=False).hexdigest()

    def in_zotero(file: str, content: bytes) -> bool:
        """Whether Zotero has this content."""
        if DOWNLOAD:
            target = directory / "downloaded"
            remote.download(file, target)
            if target.read_bytes() != content:
                return False
        return bool(children()[file]["md5"] == md5(content))

    def children() -> dict[str, Json]:
        found: list[Any] = [each["data"] for each in remote.query_all(Kind.ITEM, {}, f"items/{book}/children").objects]
        return {str(each["key"]): each for each in found}

    def sync() -> None:
        # The first one that ends may have begun before the latest changes, the second one has not
        for _ in range(2):
            before = time.time()
            ann.post(f"{API}/zotero/libraries/copy/synchronize").raise_for_status()
            for _ in range(600):
                status = ann.get(f"{API}/zotero/libraries/copy/status").json()
                assert not status["error"], status["error"]
                if (status["synchronized"] or 0) > before and status["phase"] is None:
                    running.settle()
                    if status["problems"] or status["conflicts"]:
                        print("     synchronization:", status["problems"], status["conflicts"])
                    break
                time.sleep(0.2)
            else:
                raise AssertionError("The synchronization takes too long")

    # Everything below belongs to this book, so it is deleted with it
    [created] = ann.post(items("direct"), json=[{"type": "book", "fields": {"title": TITLE}}]).json()
    assert created["status"] == "saved", created["message"]
    book: str = created["key"]

    def clean() -> None:
        keys = [*children(), book]
        remote.delete(Kind.ITEM, keys, remote.objects(Kind.ITEM, keys)[1])
        left = remote.objects(Kind.ITEM, keys)[0]
        check("everything is deleted again", not left, len(left))

    stack.callback(clean)

    # 1. Without a copy
    one = "Größe\r\n".encode()
    response = ann.post(
        f"{items('direct')}/{book}/files",
        params={"name": "Größe 1.txt"},
        content=one,
        headers={"Content-Type": "text/plain"},
    )
    check("a file is added (direct)", response.status_code == 200, "" if response.is_success else response.text[:300])
    file: str = response.json()["key"]
    before = children()[file]
    check("Zotero has it", in_zotero(file, one))
    if DOWNLOAD:
        check("it can be read (direct)", read("direct", file) == (one, md5(one)))
    check("it is changed (direct)", write("direct", file, b"two", md5(one)) == 200)
    after = children()[file]
    check("Zotero has the new file", in_zotero(file, b"two"))
    same = ("filename", "title", "contentType", "parentItem", "linkMode")
    check("the rest stays", all(after[name] == before[name] for name in same), {name: after[name] for name in same})
    late = write("direct", file, b"late", md5(one))
    check("a late change is refused", late == 409 and in_zotero(file, b"two"), late)

    # 2. With a copy
    sync()
    if DOWNLOAD:
        check("the copy reads the file from Zotero", read("copy", file) == (b"two", md5(b"two")))
    response = ann.post(f"{items('copy')}/{book}/files", params={"name": "2.txt"}, content=b"new")
    check("a file is added (copy)", response.status_code == 200, "" if response.is_success else response.text[:300])
    second: str = response.json()["key"]
    sync()
    check("Zotero has it after the synchronization", in_zotero(second, b"new"))
    changed = write("copy", second, b"three", md5(b"new"))
    check("it is changed (copy)", changed == 200 and read("copy", second) == (b"three", md5(b"three")), changed)
    sync()
    check("Zotero has the new file after the synchronization", in_zotero(second, b"three"))
    check("there are still two files", len(children()) == 2, len(children()))

    # 3. Both sides change it before a synchronization
    theirs, mine = write("direct", second, b"theirs", md5(b"three")), write("copy", second, b"mine", md5(b"three"))
    sync()
    sync()
    files = {each["filename"]: name for name, each in children().items() if name != file}
    print("     files:", list(files))
    others = [name for name in files.values() if name != second]
    kept = len(others) == 1 and in_zotero(others[0], b"mine") and in_zotero(second, b"theirs")
    check("both versions are kept", kept, (theirs, mine))
    if DOWNLOAD:
        check("the copy has Zotero's version", read("copy", second)[0] == b"theirs")


with ExitStack() as context:
    try:
        main(context)
    except Exception as error:  # noqa: BLE001
        failures += 1
        # Without the values of variables, so that the key cannot appear
        traceback.print_exc(limit=-3)
        print("FAIL", type(error).__name__)
print(f"{failures} failures")
sys.exit(bool(failures))
