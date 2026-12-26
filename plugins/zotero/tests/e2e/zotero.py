"""Runs a server that behaves like Zotero's web API, and prints its address.

The lines `read-only` and `writable` on its input change what the key allows. It ends when its input is closed.
"""

import sys

from zotero_replica.testing import FakeZotero

with FakeZotero(*sys.argv[2:], key=sys.argv[1]) as zotero:
    print(zotero.endpoint, flush=True)
    for line in sys.stdin:
        zotero.can_write = line.strip() == "writable"
        print("done", flush=True)
