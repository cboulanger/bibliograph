"""Names and the texts by which they are sorted."""

import re
import secrets
import unicodedata

from bibliograph.plugin_api import Creator

_YEAR = re.compile(r"(?<!\d)\d{4}(?!\d)")

KEY_LETTERS = "23456789ABCDEFGHIJKLMNPQRSTUVWXYZ"
"""Those of Zotero, which accepts keys that the client has chosen"""


def new_key() -> str:
    """A random key for an item or folder."""
    return "".join(secrets.choice(KEY_LETTERS) for _ in range(8))


def sort_text(text: str) -> str:
    """The text without case and accents, so that `Ä` comes next to `A`."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(character for character in decomposed if not unicodedata.combining(character)).strip()


def inverted(creator: Creator) -> str:
    """The printed name with the family name first."""
    return (
        f"{creator.family}, {creator.given}"
        if creator.given and creator.family
        else creator.family or creator.given or ""
    )


def year_of(date: str) -> str:
    """The first number with four digits in a date as printed, or nothing."""
    found = _YEAR.search(date)
    return found.group() if found else ""
