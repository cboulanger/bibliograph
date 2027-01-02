"""Starts the process with the graphs and talks to it, see `worker.py`."""

import json
import os
import socket
import subprocess
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from bibliograph.plugin_api import InvalidRequest
from pydantic import BaseModel
from pyoxigraph import Quad, RdfFormat, serialize

SECONDS = 10
"""How long a query may take"""
MEMORY = 1 << 30
"""Bytes that a query may need in addition to the graphs"""
ROWS = 10_000
"""How many results a query returns at most"""
SIZE = 8

Json = dict[str, Any]


class Answer(BaseModel):
    """What a query has returned."""

    kind: str
    """`rows` for SELECT, `boolean` for ASK, `triples` for CONSTRUCT and DESCRIBE"""
    columns: list[str] = []
    rows: list[Json] = []
    """Values by the names of the columns, in the JSON format for results of SPARQL"""
    value: bool = False
    text: str = ""
    """Triples as N-Triples"""
    cut: bool = False
    """Whether there are more results"""
    labels: dict[str, str] = {}
    """Names of the nodes in the results. Those without an address begin with `_:`"""
    aliases: dict[str, list[str]] = {}
    """Those of these nodes that items mention, with their other addresses"""


class GraphProcess:
    """The process. Only one thread at a time may send orders; reading an answer needs no lock."""

    def __init__(self) -> None:
        ours, theirs = socket.socketpair()
        with theirs:
            script = Path(__file__).with_name("worker.py")
            # `-P`: the directory of the script is not a place for modules
            self._process = subprocess.Popen(
                [sys.executable, "-P", str(script), str(theirs.fileno())],
                pass_fds=[theirs.fileno()],
                stdin=subprocess.DEVNULL,
            )
        self._channel = ours

    def stop(self) -> None:
        """End the process."""
        self._channel.close()
        self._process.kill()
        self._process.wait()

    def replace(self, graph: str, quads: Iterable[Quad], items: Iterable[str] | None = None) -> None:
        """Replace a graph.

        Args:
            graph: Its address
            quads: The new content
            items: Replace only what belongs to these items, or to nodes without an address, which begin with `_:`
        """
        data = serialize(quads, format=RdfFormat.N_QUADS) or b""
        order = {"do": "replace", "graph": graph, "items": None if items is None else list(items), "size": len(data)}
        self._send(order, data)
        if self._channel.recv(1) != b"+":
            raise ConnectionResetError

    def start_query(
        self,
        query: str,
        *,
        graphs: Iterable[str],
        entries: Iterable[str],
        base: str,
        prefixes: Mapping[str, str],
        labels: bool,
    ) -> int:
        """Start a query and return the file with the answer, for `read_answer`.

        Args:
            query: SPARQL
            graphs: The graphs of items. The query can name them
            entries: The graphs of entries that belong to them
            base: Completes relative addresses
            prefixes: Those that a query need not declare
            labels: Whether the answer contains names
        """
        output, theirs = os.pipe()
        order = {
            "do": "query",
            "query": query,
            "graphs": list(graphs),
            "entries": list(entries),
            "base": base,
            "prefixes": dict(prefixes),
            "labels": labels,
            "limit": ROWS,
            "seconds": SECONDS,
            "memory": MEMORY,
        }
        try:
            self._send(order, b"", [theirs])
        except OSError:
            os.close(output)
            raise
        finally:
            os.close(theirs)
        return output

    def _send(self, order: Json, data: bytes, files: Iterable[int] = ()) -> None:
        head = json.dumps(order).encode()
        socket.send_fds(self._channel, [b"!"], list(files))
        self._channel.sendall(len(head).to_bytes(SIZE) + head + data)


def read_answer(output: int) -> Answer:
    """Wait for the answer of a query.

    Raises:
        InvalidRequest: With a message for the user, if the query is wrong or needs too much
    """
    with open(output, "rb") as file:
        data = file.read()
    if len(data) < SIZE or len(data) != SIZE + int.from_bytes(data[:SIZE]):
        raise InvalidRequest(
            f"The query was stopped, because it took more than {SECONDS} seconds or needed too much memory. Limit it to fewer items, or check whether its parts are connected"
        )
    result = json.loads(data[SIZE:])
    if result["kind"] == "syntax":
        raise InvalidRequest(f"The query is not valid SPARQL: {result['message']}")
    if result["kind"] == "error":
        raise InvalidRequest(
            f"The query could not be answered. Queries can only read, and cannot ask other servers with SERVICE. {result['message']}"
        )
    return Answer.model_validate(result)
