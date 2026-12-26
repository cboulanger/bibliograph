"""Recognizes the usual identifiers in what users enter and in what other services answer.

Persistent identifiers are always written in the same way, so that they can be compared.
"""

DIGITS = "0123456789"


def doi_of(text: str) -> str | None:
    """The DOI if the text is one, with or without its address, or None."""
    doi = text.strip()
    for prefix in ("https://", "http://", "dx.", "doi.org/", "doi:", "DOI:"):
        doi = doi.removeprefix(prefix).strip()
    registrant, slash, name = doi.partition("/")
    number = registrant.removeprefix("10.")
    is_doi = slash and name and number != registrant and number.replace(".", "").isdecimal() and not _has_space(doi)
    return doi if is_doi else None


def isbn_of(text: str) -> str | None:
    """The ISBN without hyphens if the text is one, or None. A wrong check digit does not matter, as some are printed."""
    isbn = "".join(text.strip().upper().removeprefix("ISBN").lstrip(": ").replace("-", " ").split())
    if len(isbn) == 13 and isbn.isdecimal() and isbn[:3] in ("978", "979"):
        return isbn
    return isbn if len(isbn) == 10 and isbn[:9].isdecimal() and isbn[9] in DIGITS + "X" else None


def issn_pid(text: str) -> str | None:
    """The identifier of a journal, `urn:issn:1234-567X`, or None if the text is no ISSN."""
    issn = text.strip().lower().removeprefix("urn:").removeprefix("issn").lstrip(": ").replace("-", "").upper()
    if len(issn) != 8 or not issn[:7].isdecimal() or not issn.isascii():
        return None
    check = (11 - sum(int(digit) * (8 - place) for place, digit in enumerate(issn[:7])) % 11) % 11
    return f"urn:issn:{issn[:4]}-{issn[4:]}" if issn[7] == (DIGITS + "X")[check] else None


def orcid_pid(text: str) -> str | None:
    """The identifier of a person, `https://orcid.org/0000-…`, or None if the text is no ORCID iD."""
    orcid = text.strip().rstrip("/").rpartition("/")[2].upper()
    digits = orcid.replace("-", "")
    if len(orcid) != 19 or len(digits) != 16 or not digits[:15].isdecimal() or not digits.isascii():
        return None
    total = 0
    for digit in digits[:15]:
        total = (total + int(digit)) * 2
    check = (12 - total % 11) % 11
    if digits[15] != (DIGITS + "X")[check]:
        return None
    return "https://orcid.org/" + "-".join(digits[start : start + 4] for start in range(0, 16, 4))


def gnd_pid(text: str) -> str | None:
    """The identifier of an entry in the GND, `https://d-nb.info/gnd/…`, or None if the text is no number of the GND."""
    number = text.strip().rstrip("/").rpartition("/")[2].removeprefix("(DE-588)").upper()
    is_number = 2 <= len(number) <= 20 and number.isascii() and number.replace("-", "").replace("X", "").isdecimal()
    return f"https://d-nb.info/gnd/{number}" if is_number else None


def ror_pid(text: str) -> str | None:
    """The identifier of a research organisation, `https://ror.org/…`, or None if the text is no address of ROR."""
    number = text.strip().rstrip("/").partition("ror.org/")[2].lower()
    return f"https://ror.org/{number}" if len(number) == 9 and number.isalnum() and number.isascii() else None


def geonames_pid(text: str) -> str | None:
    """The identifier of a place, `https://sws.geonames.org/…/`, or None if the text is no address of GeoNames."""
    number = text.strip().rstrip("/").partition("geonames.org/")[2].partition("/")[0]
    return f"https://sws.geonames.org/{number}/" if number.isascii() and number.isdecimal() else None


def wikidata_pid(text: str) -> str | None:
    """The identifier of an item in Wikidata, `http://www.wikidata.org/entity/Q…`, or None if the text is none.

    Wikidata itself writes it with `http`. The address leads to the page of the item.
    """
    address, slash, last = text.strip().rstrip("/").rpartition("/")
    number = last.upper().removeprefix("Q")
    is_item = number != last.upper() and number.isascii() and number.isdecimal() and not number.startswith("0")
    is_ours = not slash or "wikidata.org/" in f"{address}/"
    return f"http://www.wikidata.org/entity/Q{number}" if is_item and is_ours else None


def split_name(name: str) -> tuple[str, str | None]:
    """The family and the given name, for services that supply only one text.

    This is a guess for names without a comma: the family name is the last word, with particles such as "van der".
    """
    family, comma, given = (part.strip() for part in name.partition(","))
    if comma:
        return (family, given or None) if family else (given, None)
    words = name.split()
    if len(words) < 2:
        return name.strip(), None
    first = next((place for place, word in enumerate(words[1:-1], 1) if word.islower()), len(words) - 1)
    return " ".join(words[first:]), " ".join(words[:first])


def _has_space(text: str) -> bool:
    return any(character.isspace() for character in text)
