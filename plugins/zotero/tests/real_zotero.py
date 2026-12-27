"""Checks relations against the real Zotero, in an empty group made for tests.

Run in the root of the Bibliograph repository:  uv run python plugins/zotero/tests/real_zotero.py
Needs BG_ZOTERO_GROUP (address or number) and BG_ZOTERO_API_KEY. Never prints the key. Refuses a group with other content.
Leaves two books with relations in the group, so that somebody can edit the note in the Zotero app. `--clean` deletes them.
With --fake it runs against the simulated server instead.
"""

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
from zotero_replica import Kind, LibraryId, Page, Remote
from zotero_replica.testing import FakeZotero

type Json = dict[str, Any]

RELATED = "http://purl.org/dc/elements/1.1/relation"
CITES = "http://purl.org/spar/cito/citesAsEvidence"
SUBJECT = "http://purl.org/dc/terms/subject"
PAGE = {"predicate": "http://purl.org/ontology/bibo/pages", "kind": "text", "object": "4"}
FIRST, SECOND = "Bibliograph test: citing book", "Bibliograph test: cited & <strange> book"
MARK = "bibliograph:relations"
API = "/api/v1/plugins"
failures = 0


def check(name: str, ok: object, detail: object = "") -> None:
    global failures
    failures += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}{f': {detail}' if detail != '' else ''}", flush=True)


def data_of(page: Page) -> list[Json]:
    objects: list[Json] = list(page.objects)
    return [{**each["data"], "version": each["version"]} for each in objects]


def everything(remote: Remote) -> list[Json]:
    return data_of(remote.query_all(Kind.ITEM, {"includeTrashed": 1}))


def main(stack: ExitStack) -> None:
    fake = None
    if "--fake" in sys.argv:
        fake = stack.enter_context(FakeZotero("groups/7"))
        group, key, endpoint = "groups/7", fake.key, fake.endpoint
    else:
        group = os.environ["BG_ZOTERO_GROUP"].strip()
        # Without the variable, the network of the cloud environment has to add the key to the requests
        key = os.environ.get("BG_ZOTERO_API_KEY", "").strip() or "added-by-the-proxy"
        endpoint = "https://api.zotero.org"
    library = LibraryId.parse(f"groups/{group}" if group.isdecimal() else group)
    remote = Remote(library, key, endpoint=endpoint)
    access = remote.access()
    check("the key can write", access.can_write, access.limit or "")
    if library.kind != "group" or not access.can_write:
        sys.exit("Stop: this must be a group that the key can write to")
    present = everything(remote)
    ours = {each["key"] for each in present if str(each.get("title", "")).startswith("Bibliograph test:")}
    other = [each for each in present if each["key"] not in ours and each.get("parentItem") not in ours]
    if other:
        sys.exit(f"Stop: the group has {len(other)} items that this script did not create")
    if ours:
        _, version = remote.objects(Kind.ITEM, sorted(ours))
        remote.delete(Kind.ITEM, sorted(ours), version)
        print(f"     deleted {len(ours)} items of an earlier run")
    if "--clean" in sys.argv:
        return

    directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
    app = make_app(directory / "data", "access_admin", "folders", "search", "zotero", "trash", "relations")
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
        response = admin.put(
            f"{API}/access_admin/library-settings/{mode}/zotero",
            json={"address": library.path, "api_key": key, "mode": mode},
        )
        assert response.status_code == 204, response.json().get("message")

    def item(mode: str, key_: str) -> Json:
        response = ann.get(f"{API}/references/libraries/{mode}/items/{key_}")
        assert response.status_code == 200, response.text
        found: Json = response.json()
        return found

    def save(mode: str, *changes: Json) -> list[Json]:
        response = ann.post(f"{API}/references/libraries/{mode}/items", json=list(changes))
        assert response.status_code == 200, response.text
        found: list[Json] = response.json()
        return found

    def sync() -> None:
        # The first one that ends may have begun before the latest changes, the second one has not
        sync_once()
        sync_once()

    def sync_once() -> None:
        before = time.time()
        ann.post(f"{API}/zotero/libraries/copy/synchronize").raise_for_status()
        for _ in range(600):
            status = ann.get(f"{API}/zotero/libraries/copy/status").json()
            assert not status["error"], status["error"]
            if (status["synchronized"] or 0) > before and status["phase"] is None:
                running.settle()
                if status["problems"] or status["conflicts"]:
                    print("     synchronization:", status["problems"], status["conflicts"])
                return
            time.sleep(0.2)
        raise AssertionError("The synchronization takes too long")

    def note_of(key_: str) -> Json | None:
        found = data_of(remote.query_all(Kind.ITEM, {}, f"items/{key_}/children"))
        return next((each for each in found if {"tag": MARK} in each["tags"]), None)

    def by_title() -> dict[str, Json]:
        return {each.get("title", ""): each for each in everything(remote)}

    # 1. Without a copy
    results = save(
        "direct", {"type": "book", "fields": {"title": FIRST}}, {"type": "book", "fields": {"title": SECOND}}
    )
    check(
        "two books are created",
        all(each["status"] == "saved" for each in results),
        [each["message"] for each in results],
    )
    one, two = (each["key"] for each in results)
    own = f"http://zotero.org/{library.path}/items/"
    text = {"predicate": SUBJECT, "kind": "text", "object": 'Ünï "quoted" <b> & \\ 漢字  two spaces', "language": "en"}
    wanted = [
        {"predicate": RELATED, "kind": "item", "object": two},
        {"predicate": CITES, "kind": "item", "object": two, "qualifiers": [PAGE]},
        text,
        {"predicate": SUBJECT, "kind": "iri", "object": "http://www.wikidata.org/entity/Q45621"},
    ]
    [result] = save("direct", {"key": one, "version": item("direct", one)["version"], "statements": wanted})
    check("relations are saved (direct)", result["status"] == "saved", result["message"])
    sent = result["current"]["statements"] if result["current"] else []
    stored = by_title()
    check("related, first end", stored[FIRST]["relations"], stored[FIRST]["relations"])
    check("related, other end", stored[SECOND]["relations"] == {"dc:relation": own + one}, stored[SECOND]["relations"])
    note = note_of(one)
    check("there is a note", note)
    if note is None:
        return
    print("---- the note as Zotero returns it\n" + note["note"] + "\n----")
    check("the lines are unchanged", f"# {MARK}\n" in note["note"] and "&lt;urn:uuid:" in note["note"])
    check("all relations are read again", item("direct", one)["statements"] == sent and len(sent) == 4, len(sent))
    check("the note is hidden", ann.get(f"{API}/references/libraries/direct/items/{one}/children").json() == [])

    # 2. The text of a note, letter by letter
    probe = {"itemType": "note", "parentItem": two, "note": note["note"], "tags": [], "relations": {}}
    written = remote.write(Kind.ITEM, [probe])
    back: Json = written.saved[0]
    again = str(remote.objects(Kind.ITEM, [back["key"]])[0][0]["note"])
    check("a note comes back letter by letter", again == note["note"], "" if again == note["note"] else again[:600])
    probes: list[str] = [back["key"]]

    # 3. How long a note can be
    for length in (100_000, 200_000, 249_000, 251_000, 300_000):
        long = "<pre>" + "x" * (length - 11) + "</pre>"
        written = remote.write(Kind.ITEM, [{**probe, "note": long}])
        if written.saved:
            probes.append(str(written.saved[0]["key"]))
            same = remote.objects(Kind.ITEM, [probes[-1]])[0][0]["note"] == long
            print(f"     a note with {length} letters: accepted, {'the same' if same else 'CHANGED'}")
        else:
            print(f"     a note with {length} letters: refused, {written.failed[0]}")
        if length <= 200_000:
            check(f"{length} letters are possible", written.saved)
    remote.delete(Kind.ITEM, probes, remote.objects(Kind.ITEM, probes)[1])

    # 4. The search for tags
    found = data_of(remote.query_all(Kind.ITEM, {"tag": MARK}))
    check("the tag finds the note", [each["key"] for each in found] == [note["key"]], len(found))

    # 5. With a copy
    sync()
    check("the copy has the same relations", item("copy", one)["statements"] == sent, item("copy", one)["statements"])
    check("the other end too", [each["object"] for each in item("copy", two)["statements"]] == [one])
    more = [*sent, {"predicate": SUBJECT, "kind": "iri", "object": "urn:x:from-the-copy"}]
    # Both sides change the note before the next synchronization can combine them
    theirs = note["note"].replace("Q45621", "Q2")
    remote.write(Kind.ITEM, [{"key": note["key"], "version": note["version"], "note": theirs}])
    [result] = save("copy", {"key": one, "version": item("copy", one)["version"], "statements": more})
    check("a change in the copy", result["status"] == "saved", result["message"])
    sync()
    sync()
    text_now = (note_of(one) or {}).get("note", "")
    check("both changes are in Zotero", "from-the-copy" in text_now and "/Q2" in text_now and "Q45621" not in text_now)
    objects = {each["object"] for each in item("copy", one)["statements"]}
    check("both changes are here", {"urn:x:from-the-copy", "http://www.wikidata.org/entity/Q2"} <= objects)

    # 6. The trash
    [result] = save(
        "direct",
        {
            "key": two,
            "version": item("direct", two)["version"],
            "statements": [
                *item("direct", two)["statements"],
                {"predicate": SUBJECT, "kind": "iri", "object": "urn:x:1"},
            ],
        },
    )
    check("a note at the other book", result["status"] == "saved" and note_of(two), result["message"])
    keep = [each for each in item("direct", two)["statements"] if each["object"] != "urn:x:1"]
    [result] = save("direct", {"key": two, "version": item("direct", two)["version"], "statements": keep})
    check(
        "without relations the note goes to the trash",
        result["status"] == "saved" and not note_of(two),
        result["message"],
    )
    trash = data_of(remote.query_all(Kind.ITEM, {}, "items/trash"))
    check("it is in Zotero's trash", len(trash) == 1, len(trash))
    shown = ann.get(f"{API}/references/libraries/direct/items", params={"trashed": True}).json()
    check("but not in that of Bibliograph", shown["total"] == 0, shown["total"])
    sync()
    check("the copy agrees", [each["object"] for each in item("copy", two)["statements"]] == [one])

    # 7. The removal of "is related to"
    rest = [each for each in item("copy", one)["statements"] if each["predicate"] != RELATED]
    [result] = save("copy", {"key": one, "version": item("copy", one)["version"], "statements": rest})
    sync()
    stored = by_title()
    check("related items are removed at both ends", not stored[FIRST]["relations"] and not stored[SECOND]["relations"])
    [result] = save("copy", {"key": one, "version": item("copy", one)["version"], "statements": [*rest, wanted[0]]})
    sync()
    check("and written again", by_title()[SECOND]["relations"] == {"dc:relation": own + one})
    print(f"Ready. '{FIRST}' stays in the group with its note.")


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
