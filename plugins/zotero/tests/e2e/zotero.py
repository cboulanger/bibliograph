"""Runs a server that behaves like Zotero's web API, and prints its address.

The lines `read-only` and `writable` on its input change what the key allows, and `remove <path>` deletes a library. It ends
when its input is closed. Libraries can have names, as in `groups/7=Books`.
"""

import sys

from zotero_replica.testing import FakeZotero

libraries = dict(argument.partition("=")[::2] for argument in sys.argv[2:])
with FakeZotero(*libraries, key=sys.argv[1]) as zotero:
    zotero.groups = {path: {"name": name} for path, name in libraries.items() if name}
    print(zotero.endpoint, flush=True)
    for line in sys.stdin:
        command, _, path = line.strip().partition(" ")
        if command == "remove":
            del zotero.libraries[path]
        else:
            zotero.can_write = command == "writable"
        print("done", flush=True)
