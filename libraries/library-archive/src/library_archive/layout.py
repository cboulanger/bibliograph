"""Where things are in an archive."""

import re

from zotero_storage import safe_name

from .model import File

MANIFEST = "manifest.json"
FOLDERS = "folders.jsonl"
NAMES = "names.jsonl"
ITEMS = "items.jsonl"
RDF = "library.rdf"
README = "README.txt"
SINGLE = frozenset({MANIFEST, FOLDERS, NAMES, ITEMS, RDF, README})

_KEY = re.compile(r"[A-Za-z0-9_-]{1,64}")
_PART = re.compile(r"[a-z][a-z0-9_]{0,63}")


def file_path(key: str, file: File) -> str:
    """The place of the file of an attachment."""
    if not _KEY.fullmatch(key):
        raise ValueError("This is not the key of an attachment")
    return f"files/{key}/{safe_name(file.name, key)}"


def part_path(part: str) -> str:
    """The place of what a program has added."""
    if not _PART.fullmatch(part):
        raise ValueError("The name of a part consists of lower-case letters, digits and '_'")
    return f"parts/{part}.json"


def is_expected(path: str) -> bool:
    """Whether an archive can contain this path. Everything else is suspicious."""
    if path in SINGLE:
        return True
    match path.split("/"):
        case ["parts", name]:
            return name.endswith(".json") and bool(_PART.fullmatch(name.removesuffix(".json")))
        case ["files", key, name]:
            return bool(_KEY.fullmatch(key)) and safe_name(name, key) == name
    return False
