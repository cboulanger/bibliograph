"""Renews `server/schema.json` from Zotero's schema: `uv run python plugins/references/update_schema.py`.

Only what Bibliograph uses is kept: types, fields and roles, with English and German names. What a field names
(`NAMES`), and which fields are long, is our own addition.
"""

import json
import urllib.request
from pathlib import Path
from typing import Any

SOURCE = "https://raw.githubusercontent.com/zotero/zotero-schema/master/schema.json"
TARGET = Path(__file__).parent / "server" / "schema.json"
LANGUAGES = {"en": "en-US", "de": "de"}
OMITTED = {"annotation"}  # Annotations of PDF files

LONG = ["abstractNote", "extra", "note"]
NAMES = {
    "journal": ["publicationTitle"],
    "publisher": ["publisher", "originalPublisher", "label", "company", "distributor", "studio"],
    "organization": [
        "institution",
        "university",
        "organization",
        "court",
        "legislativeBody",
        "issuingAuthority",
        "archive",
    ],
    "place": ["place", "originalPlace", "eventPlace"],
    "license": ["rights"],
    "language": ["language"],
}


def convert(source: dict[str, Any]) -> dict[str, Any]:
    """Reduce Zotero's schema to the form of `bibliograph.plugin_api.Schema`."""
    types: dict[str, dict[str, list[str]]] = {}
    fields: dict[str, dict[str, str]] = {}
    dates = source["meta"]["fields"]
    for entry in source["itemTypes"]:
        name = entry["itemType"]
        if name in OMITTED:
            continue
        creators = sorted(entry["creatorTypes"], key=lambda creator: not creator.get("primary"))
        types[name] = {
            "fields": [field["field"] for field in entry["fields"]],
            "creators": [creator["creatorType"] for creator in creators],
        }
        for field in entry["fields"]:
            base = field.get("baseField")
            info = fields.setdefault(field["field"], {})
            if base:
                info["base"] = base
            if dates.get(base or field["field"], {}).get("type") == "date":
                info["kind"] = "date"
    # Zotero treats the text of a note not as a field
    types["note"]["fields"] = ["note"]
    fields["note"] = {}
    fields["url"]["kind"] = "url"
    for name in LONG:
        fields[name]["kind"] = "long"
    for kind, names in NAMES.items():
        for name in names:
            fields[name]["names"] = kind

    labels = {}
    for language, locale in LANGUAGES.items():
        texts = source["locales"][locale]
        labels[language] = {
            "types": {name: texts["itemTypes"][name] for name in types},
            "fields": {name: texts["fields"].get(name) or texts["itemTypes"][name] for name in fields},
            "creators": texts["creatorTypes"],
        }
    return {"types": types, "fields": fields, "labels": labels}


if __name__ == "__main__":
    with urllib.request.urlopen(SOURCE) as response:
        schema = convert(json.load(response))
    TARGET.write_text(json.dumps(schema, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
