"""Names and the texts by which they are sorted."""

import re

from bibliograph.plugin_api import Creator

_YEAR = re.compile(r"(?<!\d)\d{4}(?!\d)")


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
