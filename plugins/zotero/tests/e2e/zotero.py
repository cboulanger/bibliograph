"""Runs a server that behaves like Zotero's web API, and prints its address. It ends when its input is closed."""

import sys

from zotero_replica.testing import FakeZotero

with FakeZotero(*sys.argv[2:], key=sys.argv[1]) as zotero:
    print(zotero.endpoint, flush=True)
    sys.stdin.read()
