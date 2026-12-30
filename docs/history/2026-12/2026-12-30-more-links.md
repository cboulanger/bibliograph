# Links for archives, licenses, languages and library catalogs

At Christian's request, the field "Archive" can be linked with ROR and the field "License" with Wikidata, in the same way as names. Languages followed, and library catalogs with their call numbers, of which an item can now have several.

## Archives and licenses

- **An archive is an organization.** The field needs no kind of its own: ROR has many archives, such as the Bundesarchiv, and the GND and Wikidata have more. The order that administrators choose applies here too, so ROR is asked first only if it is above the GND in the settings.
- **`license` is a new kind of names** (`EntityKind.LICENSE`). So far only Wikidata has entries for it, and libraries can have their own. Zotero calls the field `rights` and labels it "License".
- **Licenses in Wikidata** are items with an SPDX identifier, or with one of eight classes such as "Creative Commons license" or "copyright status". The last one is there for `public domain`. As elsewhere, the search cannot ask for subclasses. Other items are found by their number.
- **The SPDX identifier is in the note,** because the names of the licenses of Creative Commons are long and similar.
- **Addresses at Creative Commons are searched by their short name.** Many records have only `https://creativecommons.org/licenses/by/4.0/` in the field, and the window searches for the content of the field at once. Nothing is linked without the user.
- **In the graph,** the archive is connected with `relators:rps` (repository), also without a link. A linked license is connected with `dcterms:license`. The text of the field stays in `dc:rights`, because it can be any remark, and only an entry is certainly a license.
- **Tried with the real Wikidata** on 2026-12-30: `CC BY 4.0`, `CC BY-SA`, `CC BY 3.0 DE` and CC0 with the words of its address. The right license was always among the first six. "All rights reserved" is found by neither name nor class, so it needs an entry of the library.

## Languages

- **`language` is a kind of names too,** found in Wikidata. The field usually has a code, so words of two or three letters are searched as codes of ISO 639 first, and as a name only if there is no such code. In `de-CH`, the second part is a country and does not count.
- **The field keeps the code,** because citations, text recognition and the comparison with records need it.
- **In the graph,** a linked language is connected with `dcterms:language`, and the text stays in `dc:language`.

## Library catalogs and call numbers

Christian: "A single library catalog/call number makes little sense - if a linked entry exists, hide both fields and open a simple dialog where multiple catalog/call numbers entries can be entered/deleted - store as triples".

- **Each entry is a statement of the item:** `<item> bf:heldBy <catalog>`, with the name to show (`schema:name`) and the call number (`dcterms:identifier`) as details. `bf:shelfMark` would have been closer, but BIBFRAME expects a node there and not a text. Two call numbers in the same catalog are two statements.
- **A catalog without a link is a text,** so that a small library that no authority file knows can be entered too. The list therefore replaces the fields as soon as there is any entry, linked or not.
- **What is in the fields becomes the first entry** when the window opens, and is stored as a statement when it is saved.
- **The two fields keep the first entry.** Citations, RIS, BibTeX and Zotero know only them. If the last entry is deleted, they are empty and appear again. If somebody changes them in Zotero, the statements do not change.
- **One link for each entry,** because a statement has one object. `edit` of the point `names` has the option `isSingle` for this.
- **The name is stored with the statement,** so the editor shows it without asking an authority file. It does not follow when the authority file changes the name.
- **The relations show the entries too,** as "is held by", and can edit them.
- **`catalog` is a new kind for authority files.** In Wikidata, it covers catalogs, databases, repositories and everything with an ISIL, because Zotero often has the name of a library in this field. `ISBN`, `DOI` and `org` are left out of the search, as in `K10plus ISBN` and `DOI.org (Crossref)`.
- **Tried with the real Wikidata** on 2026-12-30: `de`, `ger`, `deutsch`, K10plus, WorldCat, PubMed, Crossref, SUDOC, swisscovery, the Deutsche Nationalbibliothek and the Library of Congress. All were found.
