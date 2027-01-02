"""Turns the answer of a query into what the client shows, and into the formats of the SPARQL protocol."""

import csv
import io
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import parse_qs

from bibliograph.plugin_api import InvalidRequest
from pydantic import BaseModel, Field
from pyoxigraph import RdfFormat, parse, serialize

from .process import Answer

MAX_QUERY = 100_000
RESULTS_JSON = "application/sparql-results+json"
CSV = "text/csv"
TURTLE = "text/turtle"
N_TRIPLES = "application/n-triples"
JSON_LD = "application/ld+json"
FORMATS = {N_TRIPLES: RdfFormat.N_TRIPLES, TURTLE: RdfFormat.TURTLE, JSON_LD: RdfFormat.JSON_LD}


class GraphQuery(BaseModel):
    """A query from the window."""

    libraries: list[str] = Field(min_length=1, max_length=1000)
    text: str = Field(max_length=MAX_QUERY)
    private: bool = False
    """Whether to find private statements too, in those of the libraries that the user manages"""


class Cell(BaseModel):
    """A value in the table of results."""

    text: str = ""
    """What a file with the results contains"""
    label: str = ""
    """The name of a node, or the short form of its address, if it has one"""
    address: str = ""
    """Of a node that has one, such as a person in an authority file"""
    pids: list[str] = []
    """If the node is an entry, such as a person: all of its addresses in the libraries"""
    library: str = ""
    """If the node is an item: its library"""
    key: str = ""


class Results(BaseModel):
    """What a query has found."""

    columns: list[str] = []
    rows: list[list[Cell]] = []
    turtle: str | None = None
    """Instead of a table, if the query has made triples"""
    cut: bool = False
    """Whether there are more results"""


def plain(value: Mapping[str, Any]) -> str:
    """A value as in the CSV format for results of SPARQL."""
    if value["type"] == "triple":
        return " ".join(plain(value["value"][part]) for part in ("subject", "predicate", "object"))
    text: str = value["value"]
    return f"_:{text}" if value["type"] == "bnode" else text


def short_form(iri: str, prefixes: Mapping[str, str]) -> str:
    """A term of a vocabulary such as `dcterms:creator`, or an empty text if the address has no short form."""
    for prefix, namespace in prefixes.items():
        name = iri.removeprefix(namespace)
        if name != iri and name.replace("_", "").replace("-", "").isalnum():
            return f"{prefix}:{name}"
    return ""


def results(answer: Answer, prefixes: Mapping[str, str], find_item: Callable[[str], str | None]) -> Results:
    """The answer for the window.

    Args:
        answer: What the query has returned
        prefixes: Short forms for Turtle
        find_item: Returns `library/key` for the address of an item
    """
    if answer.kind == "boolean":
        return Results(columns=["result"], rows=[[Cell(text="true" if answer.value else "false")]])
    if answer.kind == "triples":
        return Results(turtle=write_triples(answer.text, TURTLE, prefixes), cut=answer.cut)

    def cell(value: Mapping[str, Any] | None) -> Cell:
        if value is None:
            return Cell()
        text = plain(value)
        if value["type"] != "uri":
            return Cell(text=text, label=answer.labels.get(text, "") if value["type"] == "bnode" else "")
        library, _, key = (find_item(text) or "").rpartition("/")
        name = answer.labels.get(text, "")
        pids = [text, *answer.aliases[text]] if text in answer.aliases and not key else []
        return Cell(
            text=text, label=name or short_form(text, prefixes), address=text, pids=pids, library=library, key=key
        )

    rows = [[cell(row.get(column)) for column in answer.columns] for row in answer.rows]
    return Results(columns=answer.columns, rows=rows, cut=answer.cut)


def write_triples(text: str, media_type: str, prefixes: Mapping[str, str]) -> str:
    """Triples in one of the `FORMATS`, with those prefixes that are used."""
    triples = list(parse(text, RdfFormat.N_TRIPLES))
    used = {prefix: namespace for prefix, namespace in prefixes.items() if f"<{namespace}" in text}
    data = serialize(triples, format=FORMATS[media_type], prefixes=used if media_type == TURTLE else None)
    assert data is not None
    return data.decode()


def write_answer(answer: Answer, accept: str, prefixes: Mapping[str, str]) -> tuple[str, str]:
    """The answer in a format that a program accepts, and the media type."""
    wanted = [part.partition(";")[0].strip().lower() for part in accept.split(",")]
    if answer.kind == "triples":
        media_type = next((each for each in wanted if each in FORMATS), TURTLE)
        return write_triples(answer.text, media_type, prefixes), media_type
    if answer.kind == "rows" and next((each for each in wanted if each in (CSV, RESULTS_JSON)), "") == CSV:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(answer.columns)
        writer.writerows([plain(row[name]) if name in row else "" for name in answer.columns] for row in answer.rows)
        return output.getvalue(), CSV
    if answer.kind == "boolean":
        return Boolean(head={}, boolean=answer.value).model_dump_json(), RESULTS_JSON
    return Table(head={"vars": answer.columns}, results={"bindings": answer.rows}).model_dump_json(), RESULTS_JSON


class Table(BaseModel):
    """The JSON format for results of SELECT."""

    head: dict[str, list[str]]
    results: dict[str, list[dict[str, Any]]]


class Boolean(BaseModel):
    """The JSON format for results of ASK."""

    head: dict[str, str]
    boolean: bool


def read_request(query: Mapping[str, list[str]], media_type: str, body: bytes) -> GraphQuery:
    """A query from a request in one of the forms of the SPARQL protocol.

    Args:
        query: The parameters in the address
        media_type: Of the body, or an empty text for GET
        body: The body
    """
    parameters = {name: list(values) for name, values in query.items()}
    try:
        text = body.decode()
    except UnicodeDecodeError as error:
        raise InvalidRequest("The query has to be written in UTF-8") from error
    if media_type == "application/sparql-query":
        parameters["query"] = [text]
    elif media_type == "application/x-www-form-urlencoded":
        for name, values in parse_qs(text).items():
            parameters.setdefault(name, []).extend(values)
    elif media_type:
        raise InvalidRequest("Send a form or a text of the type application/sparql-query")
    if "update" in parameters:
        raise InvalidRequest("Nothing can be changed with SPARQL")
    if {"default-graph-uri", "named-graph-uri"} & parameters.keys():
        raise InvalidRequest("Choose the libraries with the parameter 'library'")
    queries = parameters.get("query", [])
    if len(queries) != 1:
        raise InvalidRequest("The parameter 'query' has to be there once")
    if not parameters.get("library"):
        raise InvalidRequest("The parameter 'library' names a library to search. It can be there several times")
    private = parameters.get("private", ["false"])
    if private not in (["true"], ["false"]):
        raise InvalidRequest("The parameter 'private' is 'true' or 'false'")
    return GraphQuery.model_construct(text=queries[0], libraries=parameters["library"], private=private == ["true"])
