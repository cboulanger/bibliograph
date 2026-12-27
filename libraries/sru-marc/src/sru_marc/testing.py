"""Answers of SRU servers, for tests. Texts are not escaped, so that they can contain entities."""


def answer(*records: str, total: int | None = None) -> str:
    """An answer with records, each of which consists of the results of `field`.

    Args:
        records: The content of each record
        total: The number of all results, if there are more than these
    """
    data = "".join(
        f'<record><recordData><record xmlns="http://www.loc.gov/MARC21/slim">{record}</record></recordData></record>'
        for record in records
    )
    count = len(records) if total is None else total
    return f'<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/"><numberOfRecords>{count}</numberOfRecords><records>{data}</records></searchRetrieveResponse>'


def field(tag: str, second: str = " ", **parts: str) -> str:
    """A field of a record.

    Args:
        tag: Its number
        second: The second indicator
        parts: By code with an underscore in front, such as `_a`. With a number behind it, such as `_a2`, a code can
            occur several times
    """
    inner = "".join(f'<subfield code="{name[1]}">{text}</subfield>' for name, text in parts.items())
    return f'<datafield tag="{tag}" ind1="1" ind2="{second}">{inner}</datafield>'
