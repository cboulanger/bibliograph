"""Converts between the LaTeX in BibTeX files and plain text.

Only what occurs in names and titles is converted. Unknown commands and formulas stay as they are.
"""

import re
import unicodedata

ACCENTS = {
    "`": "\u0300",
    "'": "\u0301",
    "^": "\u0302",
    "~": "\u0303",
    "=": "\u0304",
    "u": "\u0306",
    ".": "\u0307",
    '"': "\u0308",
    "r": "\u030a",
    "H": "\u030b",
    "v": "\u030c",
    "d": "\u0323",
    "c": "\u0327",
    "k": "\u0328",
    "b": "\u0331",
}

SYMBOLS = {
    "ss": "ß",
    "SS": "ẞ",
    "o": "ø",
    "O": "Ø",
    "l": "ł",
    "L": "Ł",
    "ae": "æ",
    "AE": "Æ",
    "oe": "œ",
    "OE": "Œ",
    "aa": "å",
    "AA": "Å",
    "i": "ı",
    "j": "ȷ",
    "dh": "ð",
    "DH": "Ð",
    "th": "þ",
    "TH": "Þ",
    "dj": "đ",
    "DJ": "Đ",
    "ng": "ŋ",
    "NG": "Ŋ",
    "P": "¶",
    "S": "§",
    "copyright": "©",
    "textcopyright": "©",
    "pounds": "£",
    "textregistered": "®",
    "texttrademark": "™",
    "textdegree": "°",
    "euro": "€",
    "texteuro": "€",
    "textendash": "–",
    "textemdash": "—",
    "textquoteleft": "‘",
    "textquoteright": "’",
    "textquotedblleft": "“",
    "textquotedblright": "”",
    "textquotesingle": "'",
    "textquotedbl": '"',
    "textasciigrave": "`",
    "quotesinglbase": "‚",
    "quotedblbase": "„",
    "glqq": "„",
    "grqq": "“",
    "flqq": "«",
    "frqq": "»",
    "guillemotleft": "«",
    "guillemotright": "»",
    "ldots": "…",
    "dots": "…",
    "textellipsis": "…",
    "textasciitilde": "~",
    "textasciicircum": "^",
    "textbackslash": "\\",
    "textbraceleft": "{",
    "textbraceright": "}",
    "textbar": "|",
    "textless": "<",
    "textgreater": ">",
    "textexclamdown": "¡",
    "textquestiondown": "¿",
    "slash": "/",
    "TeX": "TeX",
    "LaTeX": "LaTeX",
    "BibTeX": "BibTeX",
    "LaTeXe": "LaTeX2e",
    "ConTeXt": "ConTeXt",
    "LuaTeX": "LuaTeX",
    "XeTeX": "XeTeX",
    "METAFONT": "METAFONT",
    "emdash": "—",
    "endash": "–",
    "thinspace": " ",
    "unskip": "",
    "quad": " ",
    "space": " ",
    "newline": " ",
    "par": " ",
}

WITHOUT_EFFECT = frozenset(
    [
        "emph",
        "textit",
        "textbf",
        "textsc",
        "textrm",
        "textsf",
        "texttt",
        "textup",
        "textnormal",
        "text",
        "mbox",
        "hbox",
        "it",
        "bf",
        "sc",
        "rm",
        "sf",
        "tt",
        "em",
        "sl",
        "url",
        "path",
        "noopsort",
        "relax",
        "protect",
        "uppercase",
        "lowercase",
        "MakeUppercase",
        "enquote",
        "nocase",
    ]
)
"""Commands that are left out, while their argument stays"""

_ESCAPED = {
    "\\": "\\textbackslash{}",
    "{": "\\textbraceleft{}",
    "}": "\\textbraceright{}",
    "~": "\\textasciitilde{}",
    "^": "\\textasciicircum{}",
    "`": "\\textasciigrave{}",
    "&": "\\&",
    "%": "\\%",
    "$": "\\$",
    "#": "\\#",
    "_": "\\_",
}

_SPECIAL = re.compile(r"[\\{}$~`'\-]|[ \t\r\n]+")
_WHITE_SPACE = re.compile(r"[ \t\r\n]+")
_COMMAND = re.compile(r"\\(?:[A-Za-z]+|[\s\S])")


def to_text(latex: str) -> str:
    """The text of a value. Braces are removed, and white space is reduced to single spaces."""
    parts: list[str] = []
    position = 0
    while position < len(latex):
        found = _SPECIAL.search(latex, position)
        if found is None:
            parts.append(latex[position:])
            break
        parts.append(latex[position : found.start()])
        text, position = _special(latex, found)
        parts.append(text)
    # Not split() without an argument, which would remove protected spaces
    return " ".join(part for part in _WHITE_SPACE.split(unicodedata.normalize("NFC", "".join(parts))) if part)


def _special(latex: str, found: re.Match[str]) -> tuple[str, int]:
    """What stands for the special characters that were found, and the position after them."""
    start, end = found.span()
    match found.group()[0]:
        case "\\":
            return _command(latex, start)
        case "{" | "}":
            return "", end
        case "$":
            close = latex.find("$", end)
            return (latex[start:], len(latex)) if close < 0 else (latex[start : close + 1], close + 1)
        case "~":
            return " ", end
        case "`":
            return ("“", end + 1) if latex.startswith("`", end) else ("‘", end)
        case "'":
            return ("”", end + 1) if latex.startswith("'", end) else ("'", end)
        case "-":
            if latex.startswith("--", end):
                return "—", end + 2
            return ("–", end + 1) if latex.startswith("-", end) else ("-", end)
        case _:
            return " ", end


def _command(latex: str, start: int) -> tuple[str, int]:
    found = _COMMAND.match(latex, start)
    if found is None:
        return "\\", start + 1  # At the end
    name, end = found.group()[1:], found.end()
    if name in ACCENTS:
        accented = _accented(latex, name, end)
        if accented is not None:
            return accented
    if not name.isalpha() or not name.isascii():
        if name in "-/@":
            return "", end
        return (name, end) if name in "&%$#_{}" else (" " if name.isspace() or name in "\\,;:!" else name, end)
    if name in SYMBOLS or name in WITHOUT_EFFECT:
        # A space only ends the name of the command
        while latex[end : end + 1].isspace():
            end += 1
        return SYMBOLS.get(name, ""), end
    # Of an unknown command, only the argument is of use
    has_argument = latex.startswith("{", end) and not latex.startswith("{}", end)
    return "" if has_argument else found.group(), end


def _accented(latex: str, accent: str, position: int) -> tuple[str, int] | None:
    """A letter with an accent, or None if this is no accent."""
    if accent.isalpha() and latex[position : position + 1] not in ("{", " ", "\\"):
        return None
    while latex[position : position + 1].isspace():
        position += 1
    braces = 0
    while latex[position : position + 1] == "{":
        braces += 1
        position += 1
    if latex.startswith(("\\i", "\\j"), position) and not latex[position + 2 : position + 3].isalpha():
        letter, position = latex[position + 1], position + 2
        if not braces and latex[position : position + 1] == " ":
            position += 1
    else:
        letter = latex[position : position + 1]
        if not letter.isalpha():
            # An accent without a letter. The braces are removed elsewhere
            return ("", position - braces) if letter == "}" else None
        position += 1
    # What follows in the same braces has no accent
    return unicodedata.normalize("NFC", letter + ACCENTS[accent]), position


def from_text(text: str) -> str:
    """The value that `to_text` turns into the text again. Letters with accents, formulas and commands stay as they are."""
    parts = text.split("$")
    result = [_escaped(parts[0])]
    index = 1
    while index < len(parts):
        if index + 1 < len(parts) and _is_formula(parts[index]):
            result += [f"${parts[index]}$", _escaped(parts[index + 1])]
            index += 2
        else:
            result += ["\\$", _escaped(parts[index])]
            index += 1
    return "".join(result)


def _is_formula(text: str) -> bool:
    is_letter = len(text) == 1 and text.isalpha()
    return is_letter or (any(character in text for character in "\\^_") and is_balanced(text))


def _escaped(text: str) -> str:
    parts = []
    position = 0
    while position < len(text):
        found = _COMMAND.match(text, position)
        if found and found.end() - position > 2 and to_text(found.group()) == found.group():
            parts.append(found.group())
            position = found.end()
            if text[position : position + 1].isspace() or not text[position:]:
                continue
            parts.append("{}")
        else:
            parts.append(_ESCAPED.get(text[position], text[position]))
            position += 1
    escaped = "".join(parts)
    return escaped.replace("--", "-{}-").replace("--", "-{}-").replace("''", "'{}'").replace("''", "'{}'")


def is_balanced(latex: str) -> bool:
    """Whether each brace has its counterpart."""
    depth = 0
    for character in latex:
        depth += (character == "{") - (character == "}")
        if depth < 0:
            return False
    return depth == 0
