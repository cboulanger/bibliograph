# Links for archives and licenses

At Christian's request, the field "Archive" can be linked with ROR and the field "License" with Wikidata, in the same way as names.

## Decisions

- **An archive is an organization.** The field needs no kind of its own: ROR has many archives, such as the Bundesarchiv, and the GND and Wikidata have more. The order that administrators choose applies here too, so ROR is asked first only if it is above the GND in the settings.
- **`license` is a new kind of names** (`EntityKind.LICENSE`). So far only Wikidata has entries for it, and libraries can have their own. Zotero calls the field `rights` and labels it "License".
- **Licenses in Wikidata** are items with an SPDX identifier, or with one of eight classes such as "Creative Commons license" or "copyright status". The last one is there for `public domain`. As elsewhere, the search cannot ask for subclasses. Other items are found by their number.
- **The SPDX identifier is in the note,** because the names of the licenses of Creative Commons are long and similar.
- **Addresses at Creative Commons are searched by their short name.** Many records have only `https://creativecommons.org/licenses/by/4.0/` in the field, and the window searches for the content of the field at once. Nothing is linked without the user.
- **In the graph,** the archive is connected with `relators:rps` (repository), also without a link. A linked license is connected with `dcterms:license`. The text of the field stays in `dc:rights`, because it can be any remark, and only an entry is certainly a license.
- **Tried with the real Wikidata** on 2026-12-30: `CC BY 4.0`, `CC BY-SA`, `CC BY 3.0 DE` and CC0 with the words of its address. The right license was always among the first six. "All rights reserved" is found by neither name nor class, so it needs an entry of the library.
