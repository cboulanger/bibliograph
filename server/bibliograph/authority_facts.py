"""What authority files say about their entries, as statements of a knowledge graph.

All authority files use these predicates, so that one question finds the entries of all files.
"""

from datetime import date

from bibliograph.library_api import ObjectKind, Statement

SCHEMA = "http://schema.org/"
XSD = "http://www.w3.org/2001/XMLSchema#"
LABEL = "http://www.w3.org/2000/01/rdf-schema#label"

BORN = SCHEMA + "birthDate"
DIED = SCHEMA + "deathDate"
OCCUPATION = SCHEMA + "hasOccupation"
WORKPLACE = SCHEMA + "workLocation"
"""Where a person was active"""
AFFILIATION = SCHEMA + "affiliation"
LOCATION = SCHEMA + "location"
"""Where an organisation is"""
REGION = SCHEMA + "addressRegion"
COUNTRY = SCHEMA + "addressCountry"

MAX_TEXT = 300


def text_fact(predicate: str, text: str, subject: str = "") -> list[Statement]:
    """That something has a text, or nothing if the text is empty.

    Args:
        predicate: One of the above
        text: As the authority file writes it
        subject: Empty: the entry itself
    """
    short = " ".join(text.split())[:MAX_TEXT].strip()
    return [Statement(subject=subject, predicate=predicate, kind=ObjectKind.TEXT, object=short)] if short else []


def node_fact(predicate: str, pid: str | None, label: str) -> list[Statement]:
    """That the entry is connected with another one, and the name of that one. Nothing if its address is not known."""
    if not pid:
        return []
    return [Statement(predicate=predicate, kind=ObjectKind.IRI, object=pid), *text_fact(LABEL, label, pid)]


def date_fact(predicate: str, text: str) -> list[Statement]:
    """A date such as `1749`, `1749-08` or `1749-08-28`, or nothing if it is written in another way.

    Years before 1 are left out too: programs do not agree which year `0000` is.
    """
    parts = text.split("-")
    if [len(part) for part in parts] != [4, 2, 2][: len(parts)] or not text.isascii():
        return []
    if not all(part.isdecimal() for part in parts):
        return []
    year, month, day = [*map(int, parts), 1, 1][:3]
    try:
        date(year, month, day)
    except ValueError:
        return []
    datatype = XSD + ("gYear", "gYearMonth", "date")[len(parts) - 1]
    return [Statement(predicate=predicate, kind=ObjectKind.TEXT, object=text, datatype=datatype)]
