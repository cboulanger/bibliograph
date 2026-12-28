"""Keys of attachments."""

import re

KEY_LETTERS = "23456789ABCDEFGHIJKLMNPQRSTUVWXYZ"
"""Zotero leaves out letters that look like digits, in the keys that it chooses itself"""
_KEY = re.compile(r"[0-9A-Z]{8}")


def is_key(text: str) -> bool:
    """Whether this can be the key of an object. Keys become parts of paths, so check those from outside."""
    return bool(_KEY.fullmatch(text))
