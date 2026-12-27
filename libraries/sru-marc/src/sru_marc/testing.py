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


def explanation(title: str = "", indexes: str = "", schemas: str = "") -> str:
    """The description that a server gives of itself.

    Args:
        title: Name of the database
        indexes: Results of `index`
        schemas: Results of `schema`
    """
    database = f"<databaseInfo><title>{title}</title></databaseInfo>" if title else ""
    return f'<explainResponse xmlns="http://www.loc.gov/zing/srw/"><record><recordData><explain xmlns="http://explain.z3950.org/dtd/2.0/">{database}<indexInfo>{indexes}</indexInfo><schemaInfo>{schemas}</schemaInfo></explain></recordData></record></explainResponse>'


def index(name: str, title: str = "") -> str:
    """An index of a server.

    Args:
        name: With the set in front, such as `dc.title`
        title: For users
    """
    prefix, _, rest = name.rpartition(".")
    return f'<index><title>{title}</title><map><name set="{prefix}">{rest}</name></map></index>'


def schema(name: str, identifier: str = "http://www.loc.gov/MARC21/slim", title: str = "") -> str:
    """A format of a server, by default MARC 21."""
    return f'<schema identifier="{identifier}" name="{name}"><title>{title}</title></schema>'
