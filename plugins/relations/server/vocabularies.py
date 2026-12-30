"""The predicates that users can choose without knowing their addresses.

The terms were compared with the published ontologies on 2026-12-26: DCMI Metadata Terms, CiTO and schema.org. CiTO states the
opposite of each term, and Dublin Core has pairs of terms. The labels are our own.
"""

from bibliograph.plugin_api import SAME_RECORD, ObjectKind, Term, Vocabulary

DC = "http://purl.org/dc/elements/1.1/"
DCTERMS = "http://purl.org/dc/terms/"
CITO = "http://purl.org/spar/cito/"
SCHEMA = "http://schema.org/"
BIBO = "http://purl.org/ontology/bibo/"
OWL = "http://www.w3.org/2002/07/owl#"
BIBFRAME = "http://id.loc.gov/ontologies/bibframe/"
RELATED = f"{DC}relation"
"""The predicate of Zotero's related items"""
SAME_AS = f"{OWL}sameAs"
"""Connects copies of an item in different libraries, at both ends"""
DIFFERENT_FROM = f"{OWL}differentFrom"
"""Users have decided that two items that look the same are not. The plugin `duplicates` writes it"""
RDFS = "http://www.w3.org/2000/01/rdf-schema#"

_Labels = tuple[str, str, str, str]
"""The label in English and German, then read from the object in English and German"""

_DCTERMS: dict[str, _Labels] = {
    "isPartOf": ("is part of", "ist Teil von", "has part", "hat den Teil"),
    "hasPart": ("has part", "hat den Teil", "is part of", "ist Teil von"),
    "isVersionOf": ("is a version of", "ist eine Fassung von", "has version", "hat die Fassung"),
    "hasVersion": ("has version", "hat die Fassung", "is a version of", "ist eine Fassung von"),
    "isFormatOf": (
        "is another format of",
        "ist ein anderes Format von",
        "is available in the format",
        "liegt auch vor als",
    ),
    "replaces": ("replaces", "ersetzt", "is replaced by", "wird ersetzt durch"),
    "isReplacedBy": ("is replaced by", "wird ersetzt durch", "replaces", "ersetzt"),
    "requires": ("requires", "setzt voraus", "is required by", "wird vorausgesetzt von"),
    "source": ("is derived from", "ist abgeleitet von", "is the source of", "ist die Quelle von"),
}

_DCTERMS_ABOUT: dict[str, _Labels] = {
    "subject": ("has the subject", "hat das Thema", "is the subject of", "ist Thema von"),
    "spatial": ("is about the place", "behandelt den Ort", "is a place in", "ist Ort in"),
}

_SCHEMA: dict[str, _Labels] = {
    "translationOfWork": ("is a translation of", "ist eine Übersetzung von", "is translated as", "ist übersetzt als"),
    "workTranslation": ("is translated as", "ist übersetzt als", "is a translation of", "ist eine Übersetzung von"),
}

_SCHEMA_RECORD: dict[str, _Labels] = {
    SAME_RECORD.removeprefix(SCHEMA): (
        "has the record",
        "hat den Datensatz",
        "is the record of",
        "ist der Datensatz von",
    ),
}

_CITO: dict[str, _Labels] = {
    "cites": ("cites", "zitiert", "is cited by", "wird zitiert von"),
    "agreesWith": ("agrees with", "stimmt überein mit", "is agreed with by", "findet Zustimmung in"),
    "citesAsAuthority": (
        "cites as authority",
        "zitiert als Autorität",
        "is cited as authority by",
        "wird als Autorität zitiert von",
    ),
    "citesAsDataSource": (
        "cites as data source",
        "zitiert als Datenquelle",
        "is cited as data source by",
        "wird als Datenquelle zitiert von",
    ),
    "citesAsEvidence": (
        "cites as evidence",
        "zitiert als Beleg",
        "is cited as evidence by",
        "wird als Beleg zitiert von",
    ),
    "citesAsRecommendedReading": (
        "recommends for reading",
        "empfiehlt zur Lektüre",
        "is recommended for reading by",
        "wird zur Lektüre empfohlen von",
    ),
    "citesForInformation": (
        "cites for information",
        "zitiert zur Information",
        "is cited for information by",
        "wird zur Information zitiert von",
    ),
    "confirms": ("confirms", "bestätigt", "is confirmed by", "wird bestätigt von"),
    "corrects": ("corrects", "berichtigt", "is corrected by", "wird berichtigt von"),
    "critiques": ("critiques", "kritisiert", "is critiqued by", "wird kritisiert von"),
    "describes": ("describes", "beschreibt", "is described by", "wird beschrieben von"),
    "disagreesWith": ("disagrees with", "widerspricht", "is disagreed with by", "findet Widerspruch in"),
    "discusses": ("discusses", "diskutiert", "is discussed by", "wird diskutiert von"),
    "disputes": ("disputes", "bestreitet", "is disputed by", "wird bestritten von"),
    "documents": ("documents", "dokumentiert", "is documented by", "wird dokumentiert von"),
    "extends": ("extends", "erweitert", "is extended by", "wird erweitert von"),
    "includesQuotationFrom": (
        "includes a quotation from",
        "enthält ein Zitat aus",
        "provides a quotation for",
        "liefert ein Zitat für",
    ),
    "obtainsBackgroundFrom": (
        "obtains background from",
        "bezieht Hintergrund aus",
        "gives background to",
        "gibt Hintergrund für",
    ),
    "obtainsSupportFrom": ("obtains support from", "stützt sich auf", "gives support to", "stützt"),
    "qualifies": ("qualifies", "schränkt ein", "is qualified by", "wird eingeschränkt von"),
    "refutes": ("refutes", "widerlegt", "is refuted by", "wird widerlegt von"),
    "repliesTo": ("replies to", "antwortet auf", "has a reply from", "erhält Antwort von"),
    "retracts": ("retracts", "zieht zurück", "is retracted by", "wird zurückgezogen von"),
    "reviews": ("reviews", "bespricht", "is reviewed by", "wird besprochen von"),
    "supports": ("supports", "unterstützt", "is supported by", "wird unterstützt von"),
    "updates": ("updates", "aktualisiert", "is updated by", "wird aktualisiert von"),
    "usesDataFrom": ("uses data from", "verwendet Daten aus", "provides data for", "liefert Daten für"),
    "usesMethodIn": (
        "uses the method in",
        "verwendet die Methode aus",
        "provides the method for",
        "liefert die Methode für",
    ),
}


def _terms(namespace: str, labels: dict[str, _Labels], expects: ObjectKind = ObjectKind.ITEM) -> list[Term]:
    return [
        Term(
            iri=f"{namespace}{name}",
            labels={"en": english, "de": german},
            inverse={"en": inverse_english, "de": inverse_german},
            expects=expects,
        )
        for name, (english, german, inverse_english, inverse_german) in labels.items()
    ]


def _qualifiers(namespace: str, labels: dict[str, tuple[str, str]], *, is_date: bool = False) -> list[Term]:
    """Terms for what is said about a relation. Nobody reads them from the other end."""
    return [
        Term(
            iri=namespace + name,
            labels={"en": english, "de": german},
            inverse={},
            expects=ObjectKind.TEXT,
            qualifies=True,
            is_date=is_date,
        )
        for name, (english, german) in labels.items()
    ]


VOCABULARIES = (
    Vocabulary(
        prefix="dc",
        namespace=DC,
        label="Dublin Core",
        acronym="DC",
        terms=_terms(DC, {"relation": ("is related to", "ist verwandt mit", "is related to", "ist verwandt mit")}),
    ),
    Vocabulary(
        prefix="dcterms",
        namespace=DCTERMS,
        label="Dublin Core Terms",
        acronym="DCTERMS",
        terms=[*_terms(DCTERMS, _DCTERMS), *_terms(DCTERMS, _DCTERMS_ABOUT, ObjectKind.IRI)],
    ),
    Vocabulary(
        prefix="schema",
        namespace=SCHEMA,
        label="Schema.org",
        acronym="Schema.org",
        terms=[
            *_terms(SCHEMA, _SCHEMA),
            *_terms(SCHEMA, _SCHEMA_RECORD, ObjectKind.IRI),
            *_qualifiers(SCHEMA, {"startDate": ("from", "von"), "endDate": ("until", "bis")}, is_date=True),
        ],
    ),
    Vocabulary(
        prefix="owl",
        namespace=OWL,
        label="OWL",
        acronym="OWL",
        # Zotero writes it when somebody copies an item into another library
        terms=_terms(
            OWL,
            {
                "sameAs": ("is the same as", "ist dasselbe wie", "is the same as", "ist dasselbe wie"),
                "differentFrom": (
                    "is not the same as",
                    "ist nicht dasselbe wie",
                    "is not the same as",
                    "ist nicht dasselbe wie",
                ),
            },
            ObjectKind.IRI,
        ),
    ),
    Vocabulary(prefix="cito", namespace=CITO, label="CiTO", acronym="CiTO", terms=_terms(CITO, _CITO)),
    # The editor writes it for library catalogues, see `Holdings` in the client of `references`
    Vocabulary(
        prefix="bf",
        namespace=BIBFRAME,
        label="BIBFRAME",
        acronym="BIBFRAME",
        terms=_terms(BIBFRAME, {"heldBy": ("is held by", "ist vorhanden in", "holds", "besitzt")}, ObjectKind.IRI),
    ),
    # Places in the object of the relation, as in the citations of citation styles
    Vocabulary(
        prefix="bibo",
        namespace=BIBO,
        label="Bibliographic Ontology",
        acronym="BIBO",
        terms=_qualifiers(
            BIBO,
            {
                "pages": ("page", "Seite"),
                "chapter": ("chapter", "Kapitel"),
                "section": ("section", "Abschnitt"),
                "volume": ("volume", "Band"),
                "locator": ("other place", "andere Stelle"),
            },
        ),
    ),
    # Again, because users see the terms in this order
    Vocabulary(
        prefix="dc",
        namespace=DC,
        label="Dublin Core",
        acronym="DC",
        terms=_qualifiers(DC, {"source": ("source", "Quelle")}),
    ),
    Vocabulary(
        prefix="rdfs",
        namespace=RDFS,
        label="RDF Schema",
        acronym="RDFS",
        terms=_qualifiers(RDFS, {"comment": ("note", "Anmerkung")}),
    ),
    # Details of `bf:heldBy`. They come last, because the first detail is the one that a new line in the window has
    Vocabulary(
        prefix="schema",
        namespace=SCHEMA,
        label="Schema.org",
        acronym="Schema.org",
        terms=_qualifiers(SCHEMA, {"name": ("name shown", "angezeigter Name")}),
    ),
    Vocabulary(
        prefix="dcterms",
        namespace=DCTERMS,
        label="Dublin Core Terms",
        acronym="DCTERMS",
        terms=_qualifiers(DCTERMS, {"identifier": ("call number", "Signatur")}),
    ),
)
