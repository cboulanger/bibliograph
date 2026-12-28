"""The list of catalogues in the settings: what administrators enter, and how they get help with it."""

from collections.abc import Mapping, Sequence
from dataclasses import fields
from urllib.parse import urlsplit

from bibliograph.plugin_api import (
    EntryField,
    EntryList,
    EntryOption,
    FoundItem,
    InvalidRequest,
    LookUp,
    NotFound,
    PluginContext,
    ServiceUnavailable,
    SettingEntry,
    Trial,
    TrialResult,
    isbn_of,
)
from pydantic import JsonValue
from sru_marc import Explanation, Index, NoSruServer, SruError, explain

from .sru import ARK, LCCN, WITHOUT_ACCENTS, Catalog, SruSource

KNOWN = [
    SettingEntry(
        id="k10plus",
        values={
            "name": "K10plus",
            "address": "https://sru.k10plus.de/opac-de-627",
            "schema": "marcxml",
            "words": 'pica.all="{word}"',
            "isbn": 'pica.isb="{isbn}"',
            "page": "https://opac.k10plus.de/DB=2.299/PPNSET?PPN={id}",
            "record": 'pica.ppn="{id}"',
        },
    ),
    SettingEntry(
        id="dnb",
        values={
            "name": "Deutsche Nationalbibliothek",
            "address": "https://services.dnb.de/sru/dnb",
            "schema": "MARC21-xml",
            "words": 'WOE="{word}"',
            "isbn": 'NUM="{isbn}"',
            "page": "https://d-nb.info/{id}",
            "record": 'IDN="{id}"',
            "title": 'TIT="{word}"',
            "author": 'PER="{word}"',
        },
    ),
    SettingEntry(
        id="loc",
        values={
            "name": "Library of Congress",
            "address": "https://lx2.loc.gov/sru/lcdb",
            "schema": "marcxml",
            "words": 'cql.anywhere="{word}"',
            "isbn": 'bath.isbn="{isbn}"',
            "page": "https://lccn.loc.gov/{id}",
            "record": 'bath.lccn="{id}"',
            "title": 'dc.title="{word}"',
            "author": 'dc.creator="{word}"',
            "number": LCCN,
            "letters": WITHOUT_ACCENTS,
        },
        enabled=False,
    ),
    SettingEntry(
        id="bl",
        values={
            "name": "British Library",
            "address": "https://eu06.alma.exlibrisgroup.com/view/sru/44BL_MAIN",
            "schema": "marcxml",
            "words": 'alma.all_for_ui="{word}"',
            "isbn": 'alma.isbn="{isbn}"',
            "page": "https://catalogue.bl.uk/nde/fulldisplay?context=L&vid=44BL_MAIN:BLL01_NDE&search_scope=MyInst_and_CI&docid=alma{id}",
            "record": 'alma.mms_id="{id}"',
            "title": 'alma.title="{word}"',
            "author": 'alma.creator="{word}"',
        },
        enabled=False,
    ),
    SettingEntry(
        id="bnf",
        values={
            "name": "Bibliothèque nationale de France",
            "address": "https://catalogue.bnf.fr/api/SRU",
            "schema": "unimarcXchange",
            "words": 'bib.anywhere all "{word}"',
            "isbn": 'bib.isbn any "{isbn} {other_isbn}"',
            "page": "https://catalogue.bnf.fr/ark:/12148/{id}",
            "record": 'bib.persistentid any "ark:/12148/{id}"',
            "title": 'bib.title all "{word}"',
            "author": 'bib.author all "{word}"',
            "number": ARK,
        },
        enabled=False,
    ),
]
"""Catalogues that the plugin brings along. Further ones are switched off at first, so that no search takes longer unasked"""

PLACES = {"dnb": 20, "loc": 30, "k10plus": 40, "bl": 50, "bnf": 60}
"""Where catalogues stand among all databases at first, see `ItemSource.suggested_place`"""

ENTRIES = EntryList(
    fields=[
        EntryField(
            id="address",
            labels={"en": "Address of the server", "de": "Adresse des Servers"},
            help={
                "en": "The library's page about its interfaces names it, often under “SRU”. What follows a “?” is left out.",
                "de": "Sie steht auf der Seite der Bibliothek über ihre Schnittstellen, oft unter „SRU“. Was hinter einem „?“ steht, wird weggelassen.",
            },
            example={"en": "https://"},
            required=True,
        ),
        EntryField(
            id="name",
            labels={"en": "Name"},
            example={"en": "Shown to users", "de": "Wird den Benutzern angezeigt"},
            required=True,
        ),
        EntryField(
            id="words",
            labels={"en": "Condition for a word", "de": "Bedingung für ein Wort"},
            choice_labels={"en": "Words are searched in", "de": "Wörter suchen in"},
            example={"en": 'For example pica.all="{word}"', "de": 'Zum Beispiel pica.all="{word}"'},
            required=True,
        ),
        EntryField(
            id="isbn",
            labels={"en": "Condition for an ISBN", "de": "Bedingung für eine ISBN"},
            choice_labels={"en": "ISBNs are searched in", "de": "ISBNs suchen in"},
            example={
                "en": 'Optional, for example pica.isb="{isbn}"',
                "de": 'Optional, zum Beispiel pica.isb="{isbn}"',
            },
        ),
        EntryField(
            id="schema",
            labels={"en": "Record format", "de": "Datensatzformat"},
            example={
                "en": "Name of MARC 21 or UNIMARC on this server",
                "de": "Name von MARC 21 oder UNIMARC auf diesem Server",
            },
            required=True,
        ),
        EntryField(
            id="page",
            labels={"en": "Page about a title", "de": "Seite über einen Titel"},
            help={
                "en": "Try a search, open one of the titles in the catalogue, and paste the address of its page here. Its number is replaced by {id}.",
                "de": "Probieren Sie eine Suche aus, öffnen Sie einen der Titel im Katalog und fügen Sie die Adresse seiner Seite hier ein. Seine Nummer wird durch {id} ersetzt.",
            },
            example={"en": "Optional", "de": "Optional"},
        ),
        EntryField(
            id="record",
            labels={"en": "Condition for the number of a title", "de": "Bedingung für die Nummer eines Titels"},
            choice_labels={"en": "Numbers of titles are searched in", "de": "Nummern von Titeln suchen in"},
            help={
                "en": "With this and the page about a title, items can be linked with their title in the catalogue and compared with it.",
                "de": "Damit und mit der Seite über einen Titel lassen sich Einträge mit ihrem Titel im Katalog verknüpfen und vergleichen.",
            },
            example={"en": 'Optional, for example pica.ppn="{id}"', "de": 'Optional, zum Beispiel pica.ppn="{id}"'},
        ),
        EntryField(
            id="title",
            labels={"en": "Condition for a word of the title", "de": "Bedingung für ein Wort des Titels"},
            choice_labels={"en": "Titles are searched in", "de": "Titel suchen in"},
            help={
                "en": "With this and the next condition, “Find records” asks for title and author separately and finds less that does not fit.",
                "de": "Damit und mit der nächsten Bedingung sucht „Datensätze finden“ getrennt nach Titel und Autor und findet weniger Unpassendes.",
            },
            example={"en": 'Optional, for example dc.title="{word}"', "de": 'Optional, zum Beispiel dc.title="{word}"'},
        ),
        EntryField(
            id="author",
            labels={"en": "Condition for the name of an author", "de": "Bedingung für den Namen eines Autors"},
            choice_labels={"en": "Authors are searched in", "de": "Autoren suchen in"},
            example={
                "en": 'Optional, for example dc.creator="{word}"',
                "de": 'Optional, zum Beispiel dc.creator="{word}"',
            },
        ),
    ],
    address="address",
    add={"en": "Add a catalogue", "de": "Katalog hinzufügen"},
    edit={"en": "Edit the catalogue", "de": "Katalog bearbeiten"},
    known=KNOWN,
    can_look_up=True,
    trial={"en": "Try a search", "de": "Suche ausprobieren"},
)

WORD_INDEXES = ("anywhere", "any", "serverchoice", "all_for_ui", "pica.all")
"""Names of indexes with all words of a record, the best first. A name without a set stands for all sets"""
ISBN_INDEXES = ("isbn", "isb")
RECORD_INDEXES = ("idn", "ppn", "mms_id", "rec.identifier")
"""Names of indexes with the number that the catalogue itself has given to a title"""
TITLE_INDEXES = ("dc.title", "alma.title", "title", "tit")
AUTHOR_INDEXES = ("dc.creator", "alma.creator", "creator", "author", "per")
MAX_TITLE = 100
RESULTS = 3
MIN_ID = 4
"""Shorter numbers could be found by chance in an address"""


def catalog_of(values: Mapping[str, str]) -> Catalog:
    """The catalogue that an entry describes."""
    return Catalog(**{field.name: values.get(field.name, "").strip() for field in fields(Catalog)})


def check(catalog: Catalog) -> tuple[str, dict[str, str]] | None:
    """The first mistake in an entry: the ID of its field, and a message by language."""
    if not catalog.address.startswith(("https://", "http://")) or not _host(catalog.address):
        return "address", {
            "en": "The address has to start with https:// or http://",
            "de": "Die Adresse muss mit https:// oder http:// beginnen",
        }
    if "{word}" not in catalog.words:
        return "words", _missing("{word}")
    if catalog.isbn and "{isbn}" not in catalog.isbn:
        return "isbn", _missing("{isbn}")
    if not catalog.schema:
        return "schema", {"en": "The record format is missing", "de": "Das Datensatzformat fehlt"}
    if catalog.page and ("{id}" not in catalog.page or not catalog.page.startswith(("https://", "http://"))):
        return "page", {
            "en": "The page about a title needs an address with {id} instead of the number of the title",
            "de": "Die Seite über einen Titel braucht eine Adresse mit {id} anstelle der Nummer des Titels",
        }
    if catalog.record and "{id}" not in catalog.record:
        return "record", _missing("{id}")
    for field, condition in (("title", catalog.title), ("author", catalog.author)):
        if condition and "{word}" not in condition:
            return field, _missing("{word}")
    return None


class Assistant:
    """Helps to enter a catalogue."""

    def __init__(self, context: PluginContext):
        """
        Args:
            context: For requests to the servers
        """
        self._context = context

    def look_up(self, values: Mapping[str, str]) -> LookUp:
        """Ask the server to describe itself."""
        address = values.get("address", "").partition("?")[0].partition("#")[0].strip()
        problem = check(Catalog("", address, "-", "{word}"))
        if problem:
            raise InvalidRequest(problem[1]["en"])
        host = _host(address)
        web = self._context.web(host, address)
        found = {"address": address}
        try:
            description = explain(lambda parameters: web.get_bytes("", parameters))
        except (NoSruServer, NotFound):
            return LookUp(
                message={
                    "en": "There is no SRU server at this address. Look for the address of the interface, which is not the one that you open in the browser to search.",
                    "de": "Unter dieser Adresse ist kein SRU-Server. Gesucht wird die Adresse der Schnittstelle, nicht die, die Sie zum Suchen im Browser öffnen.",
                },
                is_complete=False,
                is_usable=False,
                values=found,
            )
        except SruError:
            return LookUp(
                message={
                    "en": "The server answers, but does not describe itself. Fill in the fields with the help of its documentation, and try a search.",
                    "de": "Der Server antwortet, beschreibt sich aber nicht. Füllen Sie die Felder mit Hilfe seiner Dokumentation aus, und probieren Sie eine Suche aus.",
                },
                is_complete=False,
                values=found,
            )
        except ServiceUnavailable as error:
            return LookUp(
                message={
                    "en": f"The server gives no usable answer: {error}. You can try again later, or fill in the fields yourself.",
                    "de": f"Der Server gibt keine brauchbare Antwort: {error}. Sie können es später noch einmal versuchen oder die Felder selbst ausfüllen.",
                },
                is_complete=False,
                values=found,
            )
        return _complete(description, found, host)

    def try_out(self, values: Mapping[str, str], text: str) -> Trial:
        """Search in the catalogue, and convert the first titles."""
        catalog = catalog_of(values)
        problem = check(catalog)
        if problem:
            return Trial(field=problem[0], problem=problem[1])
        source = SruSource("trial", catalog, self._context.web(_host(catalog.address), catalog.address))
        try:
            page = source.find(text, 0, RESULTS)
        except SruError as error:
            return Trial(
                field=_field_of(str(error), catalog, text),
                problem={"en": str(error), "de": f"Der Server gibt keine Treffer. {error}"},
            )
        except NotFound:
            return Trial(
                field="address",
                problem={"en": "There is nothing at this address", "de": "Unter dieser Adresse ist nichts"},
            )
        except ServiceUnavailable as error:
            return Trial(problem={"en": str(error), "de": f"Der Server gibt keine brauchbare Antwort: {error}"})
        titles = [_result(found) for found in page.items]
        if page.total and not any(each.title for each in titles):
            return Trial(
                field="schema",
                problem={
                    "en": "There are results, but no titles can be read in this format",
                    "de": "Es gibt Treffer, aber in diesem Format sind keine Titel lesbar",
                },
            )
        ids = [found.id for found in page.items if len(found.id) >= MIN_ID]
        return Trial(
            total=page.total,
            results=titles,
            placeholders={"page": dict.fromkeys(sorted(ids, key=len, reverse=True), "{id}")},
        )


def convert_text(text: str) -> dict[str, JsonValue]:
    """The catalogues of the first version, which stored a line of text for each, with `|` between the parts.

    Returns:
        What the setting contains now. Lines that are not complete are left out
    """
    own: list[JsonValue] = []
    enabled: dict[str, JsonValue] = {entry.id: False for entry in KNOWN if entry.enabled}
    for line in text.splitlines():
        names = ("name", "address", "schema", "words", "isbn", "page")
        values = dict(zip(names, (part.strip() for part in line.split("|")), strict=False))
        known = next(
            (entry for entry in KNOWN if all(entry.values[name] == values.get(name, "") for name in names)), None
        )
        if known:
            enabled[known.id] = True
        elif values.get("name") and check(catalog_of(values)) is None:
            own.append(SettingEntry(id=f"own-{len(own) + 1}", values=values).model_dump())
    return {"own": own, "enabled": enabled}


def _complete(description: Explanation, found: dict[str, str], host: str) -> LookUp:
    name = description.title or host
    schemas = [schema for schema in description.schemas if schema.is_marc21 or schema.is_unimarc]
    if description.schemas and not schemas:
        others = ", ".join(schema.title or schema.name for schema in description.schemas[:5])
        return LookUp(
            message={
                "en": f"{name} answers, but supplies neither MARC 21 nor UNIMARC, only {others}. This catalogue cannot be used.",
                "de": f"{name} antwortet, liefert aber weder MARC 21 noch UNIMARC, nur {others}. Dieser Katalog kann nicht verwendet werden.",
            },
            is_complete=False,
            is_usable=False,
            values=found,
        )
    # Variants for special purposes have longer names, such as "MARC21plus-xml" beside "MARC21-xml"
    schemas.sort(key=lambda schema: (not schema.is_marc21, len(schema.name)))
    words = _find(description.indexes, WORD_INDEXES)
    isbn = _find(description.indexes, ISBN_INDEXES)
    record = _find(description.indexes, RECORD_INDEXES)
    title = _find(description.indexes, TITLE_INDEXES)
    author = _find(description.indexes, AUTHOR_INDEXES)
    found |= {
        "name": description.title,
        "schema": schemas[0].name if schemas else "",
        "words": _condition(words, "{word}") if words else "",
        "isbn": _condition(isbn, "{isbn}") if isbn else "",
        "record": _condition(record, "{id}") if record else "",
        "title": _condition(title, "{word}") if title else "",
        "author": _condition(author, "{word}") if author else "",
    }
    is_complete = all(found[field] for field in ("name", "schema", "words"))
    rest = {
        "en": "The fields below are filled in. Try a search to check them.",
        "de": "Die Felder sind ausgefüllt. Probieren Sie eine Suche aus, um sie zu prüfen.",
    }
    if not is_complete:
        rest = {
            "en": "It does not tell everything, so fill in the empty fields. Then try a search.",
            "de": "Er teilt nicht alles mit, füllen Sie deshalb die leeren Felder aus. Probieren Sie dann eine Suche aus.",
        }
    known = "MARC 21" if schemas and schemas[0].is_marc21 else "UNIMARC"
    supplies = {"en": f" and supplies {known}", "de": f" und liefert {known}"} if schemas else {"en": "", "de": ""}
    return LookUp(
        message={
            "en": f"{name} answers{supplies['en']}. {rest['en']}",
            "de": f"{name} antwortet{supplies['de']}. {rest['de']}",
        },
        is_complete=is_complete,
        values=found,
        options={
            "words": _options(description.indexes, words, "{word}"),
            "isbn": _options(description.indexes, isbn, "{isbn}"),
            "record": _options(description.indexes, record, "{id}"),
            "title": _options(description.indexes, title, "{word}"),
            "author": _options(description.indexes, author, "{word}"),
            "schema": [EntryOption(value=schema.name, label=schema.name) for schema in schemas],
        },
    )


def _find(indexes: Sequence[Index], names: Sequence[str]) -> Index | None:
    for name in names:
        for index in indexes:
            if any(name in (each.lower(), each.lower().rpartition(".")[2]) for each in index.names):
                return index
    return None


def _options(indexes: Sequence[Index], likely: Index | None, placeholder: str) -> list[EntryOption]:
    """The indexes to choose from, by title, after the one that fits best."""
    ordered = sorted(indexes, key=lambda index: (index is not likely, (index.title or index.name).casefold()))
    return [
        EntryOption(value=_condition(index, placeholder), label=_shortened(index.title or index.name), note=index.name)
        for index in ordered
    ]


def _condition(index: Index, placeholder: str) -> str:
    return f'{index.name}="{placeholder}"'


def _shortened(text: str) -> str:
    return text if len(text) <= MAX_TITLE else f"{text[: MAX_TITLE - 1].rstrip()}…"


def _result(found: FoundItem) -> TrialResult:
    names = [", ".join(filter(None, [each.family, each.given])) for each in (found.item.creators or [])[:1]]
    return TrialResult(
        title=found.item.fields.get("title", ""),
        note=" · ".join(filter(None, [*names, found.item.fields.get("date", "")])),
    )


def _field_of(reason: str, catalog: Catalog, text: str) -> str:
    """The field that is probably wrong if the server refuses a search."""
    if "schema" in reason.lower():
        return "schema"
    return "isbn" if catalog.isbn and isbn_of(text) else "words"


def _host(address: str) -> str:
    try:
        return urlsplit(address).hostname or ""
    except ValueError:
        return ""


def _missing(placeholder: str) -> dict[str, str]:
    return {
        "en": f"The condition needs {placeholder} at the place of what users enter",
        "de": f"Die Bedingung braucht {placeholder} an der Stelle dessen, was Benutzer eingeben",
    }
