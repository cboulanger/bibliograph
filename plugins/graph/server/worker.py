"""Holds the graphs and answers queries, in a process of its own. `process.py` starts it and talks to it.

A query runs in a copy of this process, which the system makes at once and without copying the memory. This copy can be
stopped at any time, cannot open files or connections, and nothing that it does reaches the graphs.

This file is started as a script, so it imports nothing of Bibliograph.
"""

import json
import os
import resource
import signal
import socket
import sys
from collections.abc import Iterable, Iterator
from itertools import islice
from typing import Any

from pyoxigraph import (
    BlankNode,
    Literal,
    NamedNode,
    Quad,
    QueryBoolean,
    QuerySolutions,
    RdfFormat,
    Store,
    Triple,
    parse,
    serialize,
)

REIFIES = NamedNode("http://www.w3.org/1999/02/22-rdf-syntax-ns#reifies")
SAME = NamedNode("http://www.w3.org/2002/07/owl#sameAs")
LABELS = [
    NamedNode(iri)
    for iri in (
        "http://purl.org/dc/terms/title",
        "http://xmlns.com/foaf/0.1/name",
        "http://www.w3.org/2000/01/rdf-schema#label",
    )
]
MERGED = NamedNode("urn:bibliograph:merged")
SIZE = 8
"""Bytes that say how long a message is"""

Json = dict[str, Any]


def remove_item(store: Store, item: NamedNode | BlankNode, graph: NamedNode) -> None:
    """Delete what is said about an item, and about the nodes without an address that belong to it."""
    waiting: list[NamedNode | BlankNode] = [item]
    seen = set(waiting)
    while waiting:
        for quad in list(store.quads_for_pattern(waiting.pop(), None, None, graph)):
            store.remove(quad)
            triple = Triple(quad.subject, quad.predicate, quad.object)
            about = [each.subject for each in store.quads_for_pattern(None, REIFIES, triple, graph)]
            for found in (*about, quad.object):
                if isinstance(found, BlankNode) and found not in seen:
                    seen.add(found)
                    waiting.append(found)


def update(store: Store, order: Json, data: bytes) -> None:
    """Replace a graph, or the items in it that are named."""
    graph = NamedNode(order["graph"])
    if order["items"] is None:
        store.remove_graph(graph)
    else:
        for item in order["items"]:
            remove_item(store, BlankNode(item[2:]) if item.startswith("_:") else NamedNode(item), graph)
    found = parse(data, RdfFormat.N_QUADS)
    if order["items"]:
        store.extend(found)
    else:
        store.bulk_extend(found)


def as_json(term: NamedNode | BlankNode | Literal | Triple) -> Json:
    """A value in the JSON format for results of SPARQL."""
    if isinstance(term, NamedNode):
        return {"type": "uri", "value": term.value}
    if isinstance(term, BlankNode):
        return {"type": "bnode", "value": term.value}
    if isinstance(term, Triple):
        parts = {"subject": term.subject, "predicate": term.predicate, "object": term.object}
        return {"type": "triple", "value": {name: as_json(part) for name, part in parts.items()}}
    if term.language:
        return {"type": "literal", "value": term.value, "xml:lang": term.language}
    if term.datatype.value == "http://www.w3.org/2001/XMLSchema#string":
        return {"type": "literal", "value": term.value}
    return {"type": "literal", "value": term.value, "datatype": term.datatype.value}


def labels(store: Store, rows: list[Json], graphs: list[NamedNode | BlankNode]) -> dict[str, str]:
    """The names of everything in the results that has one. Nodes without an address begin with `_:`, as in Turtle."""
    nodes: dict[str, NamedNode | BlankNode] = {}
    for value in (value for row in rows for value in row.values()):
        if value["type"] == "uri":
            nodes[value["value"]] = NamedNode(value["value"])
        elif value["type"] == "bnode":
            nodes[f"_:{value['value']}"] = BlankNode(value["value"])
    found: dict[str, str] = {}
    for name, node in nodes.items():
        values = (
            quad.object.value
            for predicate in LABELS
            for graph in graphs
            for quad in store.quads_for_pattern(node, predicate, None, graph)
            if isinstance(quad.object, Literal)
        )
        if label := next(values, ""):
            found[name] = label
    return found


def aliases(
    store: Store, names: Iterable[str], items: list[NamedNode | BlankNode], graphs: list[NamedNode | BlankNode]
) -> dict[str, list[str]]:
    """The other addresses of persons and the like that items mention. A profession, for example, is not among them.

    Args:
        store: The graphs
        names: What the results contain
        items: The graphs of items
        graphs: Those of entries
    """
    found: dict[str, list[str]] = {}
    for name in names:
        if name.startswith("_:"):
            continue
        node = NamedNode(name)
        if not any(next(store.quads_for_pattern(None, None, node, graph), None) for graph in items):
            continue
        others = {
            quad.object.value
            for graph in graphs
            for quad in store.quads_for_pattern(node, SAME, None, graph)
            if isinstance(quad.object, NamedNode)
        }
        found[name] = sorted(others)
    return found


def answer(store: Store, order: Json) -> Json:
    """The results of a query."""
    graphs: list[NamedNode | BlankNode] = [NamedNode(iri) for iri in order["graphs"]]
    entries: list[NamedNode | BlankNode] = [NamedNode(iri) for iri in order["entries"]]
    used = entries
    if len(entries) > 1:
        # The same triple in two graphs would be found twice
        store.extend(
            Quad(quad.subject, quad.predicate, quad.object, MERGED)
            for graph in entries
            for quad in store.quads_for_pattern(None, None, None, graph)
        )
        used = [MERGED]
    results = store.query(
        order["query"],
        base_iri=order["base"],
        prefixes=order["prefixes"],
        default_graph=[*graphs, *used],
        named_graphs=graphs,
    )
    limit: int = order["limit"]
    if isinstance(results, QueryBoolean):
        return {"kind": "boolean", "value": bool(results)}
    if isinstance(results, QuerySolutions):
        columns = [variable.value for variable in results.variables]
        solutions = list(islice(results, limit + 1))
        rows = [
            {name: as_json(value) for name in columns if (value := solution[name]) is not None}
            for solution in solutions[:limit]
        ]
        found = labels(store, rows, [*graphs, *used]) if order["labels"] else {}
        return {
            "kind": "rows",
            "columns": columns,
            "rows": rows,
            "cut": len(solutions) > limit,
            "labels": found,
            "aliases": aliases(store, found, graphs, used),
        }
    triples: dict[Triple, None] = {}
    for triple in results:
        if len(triples) == limit and triple not in triples:
            return {"kind": "triples", "text": written(triples), "cut": True}
        triples[triple] = None
    return {"kind": "triples", "text": written(triples), "cut": False}


def written(triples: dict[Triple, None]) -> str:
    """Triples as lines of text."""
    data = serialize(triples, format=RdfFormat.N_TRIPLES)
    assert data is not None
    return data.decode()


def restrict(seconds: float, memory: int) -> None:
    """Take all that a query does not need from this process."""
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        with open("/proc/self/statm") as file:
            present = int(file.read().split()[0]) * resource.getpagesize()
        resource.setrlimit(resource.RLIMIT_AS, (present + memory, present + memory))
    except (OSError, ValueError, IndexError):
        pass  # Only Linux tells how much memory a process has
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    # No connections to other servers, which `SERVICE` in a query would open
    resource.setrlimit(resource.RLIMIT_NOFILE, (0, 0))


def run_query(store: Store, order: Json, output: int) -> None:
    """Answer a query in a copy of this process, which ends here. If it ends early, the output stays incomplete."""
    try:
        restrict(order["seconds"], order["memory"])
        try:
            result = answer(store, order)
        except SyntaxError as error:
            result = {"kind": "syntax", "message": str(error)}
        except MemoryError:
            return
        except (OSError, RuntimeError, ValueError) as error:
            result = {"kind": "error", "message": str(error)}
        data = json.dumps(result).encode()
        for part in (len(data).to_bytes(SIZE), data):
            while part:
                part = part[os.write(output, part) :]
    finally:
        os._exit(0)


def messages(channel: socket.socket) -> Iterator[tuple[Json, bytes, list[int]]]:
    """Orders with their data and the files that came with them, until the other side ends."""

    def receive(size: int) -> bytes:
        parts = bytearray()
        while len(parts) < size:
            part = channel.recv(min(size - len(parts), 1 << 20))
            if not part:
                sys.exit()
            parts += part
        return bytes(parts)

    while True:
        first, files, _, _ = socket.recv_fds(channel, 1, 1)
        if not first:
            return
        order = json.loads(receive(int.from_bytes(receive(SIZE))))
        yield order, receive(order.get("size", 0)), files


def main(channel: socket.socket) -> None:
    """Carry out orders until Bibliograph ends."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGCHLD, signal.SIG_IGN)
    store = Store()
    for order, data, files in messages(channel):
        if order["do"] == "query":
            if os.fork() == 0:
                run_query(store, order, files[0])
            os.close(files[0])
        else:
            update(store, order, data)
            channel.sendall(b"+")


if __name__ == "__main__":
    main(socket.socket(fileno=int(sys.argv[1])))
