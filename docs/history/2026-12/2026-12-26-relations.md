# Relations and knowledge graph in Bibliograph 4

Spec of 2026-12-26. Christian approved it and the four recommendations at the end. Steps 1, 2, 3 and 5 are built, see [what was built](#what-was-built).

## Recommendation

**Store each triple as its own row, in the database file of the library, as part of the item.** A free-form text field remains useful for entering and exporting triples, but not for storing them. A graph database with SPARQL can be added later as a copy that is built from the rows.

- **Any predicate is allowed.** It is stored as a full address (IRI). Known vocabularies add labels and suggestions, but never restrict what can be entered.
- **The object** is another item, any IRI (a person in the GND, a Wikidata entry, a web page) or a text with a language or data type.
- **Existing data joins the graph without being entered again.** Authors, publishers, journals and their authority links are translated into triples on export.
- **Zotero is part of the design, but built last.** Related items use Zotero’s own field, all other statements a note below the item. The data model is chosen so that nothing is lost on the way there and back.

The four decisions are listed at the end.

## Starting point

Items in Bibliograph cannot point to each other today. They do have links from names to authority files, for example an ORCID iD or a GND number. These links are half of a knowledge graph already: they identify persons, organisations, journals, publishers and places by IRI.

Zotero is almost as narrow. Its app knows three predicates: `dc:relation` for related items, `owl:sameAs` for copies in other libraries, and `dc:replaces` for merged items ([app source](https://raw.githubusercontent.com/zotero/zotero/main/chrome/content/zotero/xpcom/data/relations.js)). Users can only create the first one. The server checks predicates against a fixed list, which otherwise contains only entries for the import from Mendeley ([server source](https://raw.githubusercontent.com/zotero/dataserver/master/model/Relations.inc.php)). Other predicates therefore cannot be stored in Zotero’s own field.

## Storage: text field, rows or graph database

| Question | A. Text field with Turtle or JSON-LD | B. Rows in the library file | C. Separate graph database as the original |
| --- | --- | --- | --- |
| Which items point to this one? | Reads every item | Index | Index |
| Saved together with the item | Yes | Yes | No, two databases can disagree |
| Conflicts, snapshots, trash, copying | Work as for any field | Work as for any field | All must be built again |
| Access rights per library | As today | As today | Must be built again |
| Invalid input | Can be stored, or breaks later | Refused for each triple | Refused for each triple |
| Blank nodes, lists, nested statements | Yes | No | Yes |
| Graph queries (SPARQL) | No | Through a copy | Yes |
| New dependency | A parser for RDF | None | Oxigraph or similar |

**A fails at the main purpose.** A graph is read from both ends, and a text field can be read from one only. Renaming a predicate or finding all uses of a person would also mean parsing every item.

**C is strong at queries and weak at everything else.** Bibliograph keeps each library in one file, so that a snapshot, a deletion or a change of rights covers everything in it. A second original would break this.

**B gives up blank nodes and lists.** Something without an address gets a generated one (`urn:uuid:…`), as names without an authority file do already.

### Measurement

Tested with 50,000 items and 500,000 triples in SQLite and Oxigraph 0.5.14 (median times, synthetic data, not Bibliograph’s own code).

| Task | A. Text field (JSON) | B. Rows | Oxigraph copy |
| --- | --- | --- | --- |
| Items that point to one item | 50 to 200 ms | under 0.1 ms | not measured |
| Count the uses of a predicate | 199 ms | 0.3 ms | not measured |
| Everything within three steps of an item | not measured | 0.1 ms, links between items only | 0.9 ms, all triples |
| Save the triples of one item | under 0.1 ms | 0.1 ms | not measured |
| Size on disk | 41 MB | 112 MB | 115 MB |
| Build completely | not measured | 4 s | 4 s |

Rows need almost three times the space, which is acceptable at this size. The Oxigraph copy can be rebuilt in seconds, so it never has to be backed up.

## Data model

### A statement

```sql
CREATE TABLE references_statements (
    item TEXT NOT NULL REFERENCES references_items ON DELETE CASCADE,
    number INTEGER NOT NULL,             -- order in the form
    id TEXT NOT NULL DEFAULT '',         -- urn:uuid:…; empty if there are no qualifiers
    subject TEXT NOT NULL DEFAULT '',    -- IRI; empty: the item itself
    predicate TEXT NOT NULL,             -- full IRI, never abbreviated
    kind TEXT NOT NULL,                  -- 'item', 'iri' or 'text'
    object TEXT NOT NULL,
    datatype TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (item, number),
    UNIQUE (item, subject, predicate, kind, object, datatype, language, id)
) WITHOUT ROWID;
CREATE INDEX references_statements_object ON references_statements (object, predicate);
CREATE INDEX references_statements_predicate ON references_statements (predicate);

-- What is said about a statement, such as the time in which it is valid
CREATE TABLE references_qualifiers (
    item TEXT NOT NULL,
    number INTEGER NOT NULL,
    predicate TEXT NOT NULL,
    kind TEXT NOT NULL,
    object TEXT NOT NULL,
    datatype TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (item, number, predicate, kind, object, datatype, language),
    FOREIGN KEY (item, number) REFERENCES references_statements ON DELETE CASCADE
) WITHOUT ROWID;
```

- **Every statement belongs to one item,** and is versioned, trashed, copied and deleted with it. The other item is not changed, so linking two items never causes a conflict there.
- **The subject is normally the item.** It can be another IRI, so that an item can support a claim about something else, such as “person A was a student of person B”. The item is then the source of the claim.
- **A plain statement has no ID.** As in RDF, it is identified by its content, and an item cannot contain the same one twice. So the changes of two people, or of Bibliograph and Zotero, can be combined statement by statement. A statement with qualifiers does have an ID, see the next section.
- **Limits:** 1,000 statements per item, 1,000 characters per text.

### Time and other qualifiers

A triple has no place for properties, unlike an edge in Neo4j. In RDF, the statement therefore gets a node of its own, and the period is stated about that node. There are four ways to do this:

| Way | Assessment |
| --- | --- |
| RDF 1.2: a node that refers to the triple (“reifier”) | **Recommended.** Compact, and the plain triple stays as it is |
| A node between subject and object, as Wikidata does in its RDF export | Works everywhere, but needs a second set of predicates |
| `rdf:Statement` from the first version of RDF | Works everywhere, but needs three more triples for each statement |
| One named graph for each statement | Conflicts with one graph for each library |

Example: person A was a member of B from 1990 to 1995, and again from 2001.

```turtle
:A :memberOf :B
    ~ <urn:uuid:1> {| schema:startDate "1990"^^xsd:gYear ; schema:endDate "1995"^^xsd:gYear |}
    ~ <urn:uuid:2> {| schema:startDate "2001"^^xsd:gYear |} .
```

Oxigraph 0.5.14 reads and writes this, and a SPARQL query for the members in 1992, 1998 and 2005 gave the right periods.

- **The ID is necessary** because the same triple can be true in two periods. Without it, both periods would merge into one. It is assigned when a statement gets its first qualifier.
- **Not only time:** page, source, certainty or a note are qualifiers too, without a change of the tables.
- **The plain triple is always exported as well.** It means “at some time”. Simple queries therefore find past memberships too, and a query about a point in time has to look at the qualifiers.
- **Dates** with a known year, month or day use the XML Schema types, which SPARQL can compare. Uncertain ones, such as “around 1750”, are stored in the format EDTF, which SPARQL sees only as text.
- **Conflicts:** the qualifiers of a statement are combined one by one. If two people enter different end dates, both are kept and shown as a contradiction.
- **Valid time only:** when something was entered is a different question, which the versions of items and the snapshots answer.
- **Complex cases,** such as an office with several holders, are better modelled as an entry of their own, with an IRI as subject.

RDF 1.2 was still a W3C Candidate Recommendation in November 2026. The tables do not depend on its syntax. For programs that only know RDF 1.1, the export can offer `rdf:Statement`.

### Items as nodes

An item in the same library is stored by its key, one in another library as `library/key`. The IRI is formed on export from a fixed base address: `https://<base address>/id/<library>/<key>`. Moving the server then changes a setting and no data. In a Zotero library, the IRI is the one that Zotero uses, such as http://zotero.org/groups/7/items/ABCD2345.

- **Deleted targets:** the statement stays and is shown as pointing to a deleted item, with a button to remove it.
- **Targets in other libraries:** users without access see that there is a link, but neither title nor content.
- **DOI and ISBN** are exported as identifiers, not as `owl:sameAs`. That predicate would claim that a record and a publication are the same thing.

### Vocabularies

A vocabulary has a prefix, a namespace and terms. A term has labels in several languages, a label for the opposite direction (“cites”, “is cited by”) and a hint about what it expects.

- **Shipped:** Zotero’s own predicate for “related to” (dc:relation), Dublin Core Terms for specific relations, such as part, version, translation and replacement, and CiTO for kinds of citation, such as “cites as evidence” or “critiques”.
- **Added by administrators:** a prefix and namespace, or an ontology file from which the terms are read.
- **Added by plugins:** an interface `Vocabularies`, built like `AuthoritySources`.
- **Unknown predicates** can always be entered as a full IRI. If a vocabulary is removed, its statements stay.
- **No inference and no validation** against the ontology. The reverse direction is only shown, never stored.

## Where it goes in Bibliograph

| Part | Task |
| --- | --- |
| `library_api` in the core | `Statement`, `ItemContent.statements`, `ItemChange.statements`, a query for items that point to something, functions that write statements as N-Triples and read them, and for libraries of other systems the translation between keys and IRIs |
| Plugin `references` | The table above, checks, and a new extension point for pages in the editor |
| New plugin `relations` | Vocabularies, the page in the editor, routes for incoming links |
| New plugin `graph` | Export as RDF, addresses for items, later SPARQL |

Statements are part of the item in the same way as tags: a change contains all of them, states the version it is based on, and is refused if somebody else was faster.

### In the editor

A third page “Relations” stands beside “Main” and “About”.

- **Rows with predicate and object,** grouped by predicate. Items show authors, year and title, IRIs show the name from the authority file if there is one.
- **Adding:** choose a predicate by its label, then search for an item, search in the authority files, or enter an IRI or a text. Items can also be dragged from the table.
- **“Linked from”** lists the statements of other items that point to this one. They are read-only here and lead to the other item.
- **“Edit as Turtle”** shows the same statements as text. This is the free-form field, but its content is checked and stored as rows. Blank nodes are refused with a message.

### Export as a graph

The export combines the stored statements with triples derived from the normal fields. Example:

```turtle
<https://example.org/id/books/K7PQ2M4X>
    a bibo:AcademicArticle ;
    dcterms:title "Theory of cracked pots" ;
    dcterms:creator <https://orcid.org/0000-0002-1825-0097> ;   # from the author's link
    dcterms:isPartOf <urn:issn:1234-5679> ;                      # from the journal's link
    cito:citesAsEvidence <https://example.org/id/books/R3TT9WZB> ;   # stored statement
    dcterms:subject <http://www.wikidata.org/entity/Q45621> .        # stored statement
```

- **Formats:** Turtle and JSON-LD, for a selection, a folder or a library.
- **Authors without a link** are exported with their printed name, never merged with others of the same name.
- **The address of an item** returns the page or the triples, depending on what is asked for, and respects the access rights.
- **SPARQL** runs on an Oxigraph copy with one named graph for each library. A query sees only the graphs of libraries that the user may open. [Oxigraph](https://pypi.org/project/pyoxigraph/) runs inside the server, needs no service of its own, and has the licence MIT or Apache 2.0.

## Zotero libraries

A statement goes to one of two places in Zotero, depending on its predicate.

| Statement | Place in Zotero | In Bibliograph |
| --- | --- | --- |
| `dc:relation` to an item in the same library | Zotero’s field for related items | Can be edited |
| `owl:sameAs`, `dc:replaces` | Zotero’s field, which Zotero fills itself | Shown, cannot be edited |
| Everything else | A note below the item | Can be edited |

### Related items

Zotero stores this relation in both items. In three public groups, 54 of 55 links were present in both directions, and the target of the other one was not among the items read. Bibliograph therefore writes both items, and shows the two entries as one relation. This is the only case in which linking changes the other item too.

### The note

Each item with other statements gets one child note, marked with a tag. It contains a sentence that explains it, a readable list, and a block with the statements in N-Triples:

```text
<http://zotero.org/groups/7/items/ABCD2345> <http://purl.org/spar/cito/citesAsEvidence> <http://zotero.org/groups/7/items/EFGH6789> .
<http://zotero.org/groups/7/items/ABCD2345> <http://purl.org/dc/terms/subject> <http://www.wikidata.org/entity/Q45621> .
```

N-Triples has one complete triple per line and no abbreviations. A statement with qualifiers takes a few more lines, which begin with its ID. It is a W3C format that other programs can read, it needs no additional library here, and two versions can be combined line by line.

- **The rows are a copy of the note.** Bibliograph reads the note when Zotero reports a change, and hides it among the notes of the item.
- **Changes on both sides** are combined statement by statement, as for tags today.
- **Lines that Bibliograph does not understand** are kept. A damaged note is reported and not overwritten, and the last known statements stay visible.
- **A note deleted in Zotero** removes its statements. A note in Zotero’s trash hides them until it is restored.
- **Size:** according to Zotero’s forum, notes are limited to about 250,000 characters. At roughly 150 to 200 characters per line, this is enough for about 1,000 plain statements, and for fewer with qualifiers. Beyond a safe limit, Bibliograph refuses further statements with a message.

### Why a note

| Place | Problem |
| --- | --- |
| Zotero’s field for relations | Refuses other predicates |
| The field “Extra” | Visible in the form, and read by citation styles and other plugins |
| An attached file | Needs file storage, which a group may have switched off |
| Only in Bibliograph | Nobody else sees the statements, and they are lost without Bibliograph |

The drawback of a note is that users see it in Zotero and can change it by accident. The explanation and the rules above limit the damage.

### With and without a local copy

Libraries with a synchronized copy can do everything described here. Without a copy, an item shows its own statements, but “Linked from” contains only Zotero’s related items, because finding other links would mean reading all notes.

### What this requires from the first step

- Plain statements are identified by content. Those with qualifiers carry their ID in the note.
- `dc:relation` is used exactly as Zotero writes it, so that it needs no translation.
- Items are stored by key, and the plugin of the library translates keys into IRIs.
- Statements are passed on to the plugin of the library, unlike links of names, which the store keeps to itself today.

## Steps

1. **Store:** model, tables with qualifiers, checks, incoming links, copying between libraries. When several items are copied together, links among them point to the copies.
2. **Editor:** the page “Relations” with Dublin Core Terms and CiTO, and the fields “from” and “until” for each statement.
3. **Export:** Turtle and JSON-LD with derived triples, the base address, “Edit as Turtle”, further vocabularies.
4. **Graph queries:** the Oxigraph copy and SPARQL, see their [own spec](2026-12-27-graph-queries.md).
5. **Zotero:** related items first, then the note. Until then, Zotero libraries do not offer the page “Relations”.

Each step is useful without the next one. Step 5 needs only steps 1 and 2, so it can come earlier.

## Decisions

| Question | Decision | Reason |
| --- | --- | --- |
| May an item contain statements about something other than itself? | Yes, in the data from the start; in the form only through “Edit as Turtle” | “Any type of triple” needs it, and adding it later changes the table and the API |
| Which vocabulary describes the normal fields? | BIBO with Dublin Core Terms | Closest to bibliographic item types; schema.org can follow as a second form |
| What is the permanent base address of items? | A setting that must be filled in before the first export | Published addresses should never change |
| Is SPARQL part of the first version? | No, step 4 | Steps 1 to 3 do not depend on it, and the copy can be built from existing data at any time |

## Later

- **Links of names in Zotero:** the links to ORCID, GND and so on exist only in Bibliograph today. The same note could carry them.
- **A picture of the graph** around an item.
- **Search** for items by relation in the search field.

## Limits of this check

The terms of Dublin Core, CiTO and schema.org were compared with the published ontologies when step 2 was built, those of BIBO when step 3 was built. FOAF, the types of DCMI and the relator code `pup` (place of publication) of the Library of Congress were not looked up. Zotero’s server leaves the block in the note unchanged, see [the check](#check-with-the-real-zotero). Its note editor changes white space, which is dealt with there.

## What was built

Steps 1 and 2: the storage in `references`, the interfaces in `library_api`, and the plugin `relations` with its page in the editor. These decisions were made on the way:

- **Qualifiers are stored in their order,** with their position as part of the key, and not identified by their content as in the table above. The store removes repetitions.
- **An ID exists exactly as long as a statement has qualifiers.** If a client sends a known statement without its ID, it keeps the ID. A copy in another library gets a new one, because it says something about another item.
- **Two changes at the same time** are combined in the client, in `Statements.merge`, which `Draft` uses. The server still refuses a change that is based on an old version, as for all parts of an item.
- **Libraries of other systems with a local copy** keep statements in the copy, as they do with identifiers of names. The provider can switch them off with `Schema.statements`, and `zotero` does so in both modes until step 5.
- **An item cannot be related to itself** by a statement whose subject is the item. All other combinations are allowed.
- **`editorPages`** is the new extension point of `references`, and the action `edit` saves a change of the item in the editor. The page decides nothing about versions.
- **Who cannot open a library** gets the same answer for an item in it as for a library that does not exist.
- **"Linked from" asks all libraries that the user can open.** A library that does not answer is left out, so that it cannot hide the others.
- **Names of addresses** come from the authority files. `references` asks for them as for the links of names, so that the page is updated when a name arrives.
- **Entries of authority files** are chosen in the window of the plugin `authorities`, through the extension point `names`. `relations` does not need that plugin.
- **Translations** use `translationOfWork` and `workTranslation` of schema.org, because Dublin Core has no term for them. The namespace is `http://schema.org/`, as in the context that schema.org publishes.
- **"Related to"** is `http://purl.org/dc/elements/1.1/relation`, the predicate of Zotero. The others come from `http://purl.org/dc/terms/`.
- **CiTO:** 28 of its terms are offered. The others can be entered in the short form, such as `cito:likes`.
- **Dates:** the form accepts a year, a month or a day, and from EDTF the marks `?`, `~` and `%` and `X` for unknown digits. The data can contain everything else. The address of the data type EDTF is `http://id.loc.gov/datatypes/edtf/EDTF`; its own page could not be opened, but a copy of the scheme of the Library of Congress lists it.

### Any qualifier in the form

Christian asked for qualifiers that are not only about time, for example "A cites B on page 4". The storage and the text form could do this from the start, but the form had only "from" and "until".

- **One list of details** replaces the two fields. The period is now an entry like all others, and any predicate can be entered.
- **Offered** are page, chapter, section, volume and other place (BIBO), from and until (schema.org), source (`dc:source`) and note (`rdfs:comment`). Plugins add more with `Term.qualifies`.
- **The page is that of the other item,** as in citation styles. There is no common term for the page of the citing item. It can be stated with "other place" or a predicate of one's own.
- **Text or address:** what begins with `https://`, `http://` or `urn:` is stored as an address, everything else as text.
- **A new line proposes** a page for citations and the time for all other relations.
- **What the form cannot show,** such as the language of a qualifier, stays as long as the line is not changed.

### Step 3

The plugin `graph`: export, addresses, relations as text, and further vocabularies. These decisions were made on the way:

- **pyoxigraph** reads Turtle and writes JSON-LD. Step 4 needs it anyway. Turtle is written by our own code, because Oxigraph keeps neither the order nor the short form of qualifiers.
- **Two forms of qualifiers:** Turtle uses RDF 1.2 by default. A setting changes this to `rdf:Statement`, because many programs cannot read RDF 1.2 yet. JSON-LD always has `rdf:Statement`, as there is no JSON-LD for RDF 1.2 yet.
- **Formats of `import_export`:** RDF appears in the same menu as BibTeX, through `FileFormats`. Formats can now be only for export (`can_read`), and `write` receives the ID of the library.
- **The base address** is a setting. The export refuses to work without it, instead of writing addresses that would change later.
- **Items in Zotero** have the address that Zotero uses. The new interface `ItemAddresses` supplies it, and does not depend on who exports.
- **`/id/<library>/<key>`** answers with 303 and leads to the page or to the triples, depending on the header `Accept`. It is public and tells nothing: the rights are checked at the target. For it, `@get` has the option `at_root`. The page is `#item=<library>/<key>`, which the client opens after the login.
- **Authors** have the first of their identifiers as address, the others follow with `owl:sameAs`. Names without identifiers become nodes without an address, a new one for each item. `bibo:authorList` keeps the order.
- **Left out,** because there is no suitable term or because it is not meant for others: notes, attachments, call numbers, archive, "Extra", and the number in a series. Hearings and interviews are a `bibo:Document`, because they are events in BIBO.
- **`bibo:issue` and `bibo:numVolumes`** stand at the item, although BIBO expects them at an issue or a collection. This is simpler to query.
- **Relations as text** use relative addresses: `<>`, `<KEY>` and `</library/KEY>`. The text therefore works without a base address. The known short forms need not be declared.
- **A plain triple beside the same one with qualifiers** is lost when the text is saved, because both look the same in Turtle. It says nothing that the other one does not say.
- **Relations of other items** cannot be entered as text in this item, but those of anything else with an address can.
- **Further vocabularies** are Turtle in a setting: a whole ontology or only a line with a prefix. A setting has at most 100,000 letters, and nothing is fetched from the web.

### Step 5: Zotero

Christian chose it before step 4. It is tested against `FakeZotero`, and since 2026-12-27 against the real Zotero, see [the check](#check-with-the-real-zotero).

- **N-Triples** are written and read by `bibliograph.statements` in the core, with pyoxigraph. A statement with qualifiers has a line for the triple, one with `rdf:reifies` and one for each qualifier.
- **The note is recognized by its tag** `bibliograph:relations`. The web API can search for it, so that a list of many items without a copy needs one request more and not one for each item. Without the tag it is a normal note.
- **Only our part of the note is written again:** the list for people and the block below it. What users add before and after it stays, and so do lines in the block that we do not understand.
- **A damaged note** has the tag, but no block. With a copy, the last known statements stay. Changes of the relations are refused with an explanation, all other changes of the item work. Zotero's users are not told in any other way.
- **An item without statements** has no note: it goes to Zotero's trash, where it can be restored, and is not shown in the trash of Bibliograph.
- **Several notes** can exist if two people create one at the same time, or if items are merged in Zotero. All are read, each keeps its statements, and new ones go to the first.
- **Copied and merged items:** the lines in a note keep the address of the old item. Zotero notes this address at the new item (`owl:sameAs`, `dc:replaces`), so such lines count as statements about the new one.
- **`dc:replaces` is not shown,** unlike in the plan above. It names items that do not exist any more, and nobody can do anything with it. `owl:sameAs` is shown and cannot be removed.
- **Items of our own libraries** have the address `urn:x-bibliograph:<library>:<key>` in a note. The base address of the plugin `graph` was not used, because it can be missing, and then copying an item to Zotero would fail. Only the same installation understands the address.
- **The copy in `zotero_replica`** got general rules (`Rules`) for notes that belong to an application: the item counts as changed together with its note, and both versions of a note are combined line by line. Such a note never becomes a conflict, unless somebody deletes it for good while it is changed here.
- **Without a copy,** the version of an item is the highest one of the item and its note. Lists know only that of the item, which is enough for everything but a change of the relations.
- **Without a copy, a change consists of several requests.** If the note is refused after the item was saved, the user sees a conflict and can repeat the change. If the other item of "is related to" is changed all the time, only one end has the relation.
- **"Linked from" leaves out** "is related to" if this item says the same, because Zotero writes it at both ends.
- **Limit:** a note has at most 200,000 letters. The web API accepts more, but the limit of about 250,000 that Zotero's forum names may apply elsewhere, so ours stays.
- **After the update,** libraries with a copy read all items once more from the copy, so that relations from before appear. Nothing is fetched from Zotero for it.

#### Check with the real Zotero

`plugins/zotero/tests/real_zotero.py` ran on 2026-12-27 against an empty group made for this, without failures:

- **The note comes back letter by letter,** with the block of N-Triples, qualifiers, letters outside ASCII, quotes, markup in texts and double spaces.
- **Length:** the web API accepted notes with 100,000 to 300,000 letters and returned them unchanged. Longer ones were not tried.
- **Without a copy and with one,** relations are written and read. Changes on both sides are combined, the search by tag finds the note, and a note without relations goes to the trash.
- **"Is related to"** is written and removed at both items.

**The note editor:** Christian then added a phrase to the note in the Zotero app. The editor changed the following:

- **All relations and qualifiers stayed readable.** The editor puts the note into a `<div>`, adds line breaks to the list and `rel` to the links.
- **Two spaces in a text became a space and a non-breaking one,** also in the lines. White space other than single spaces is therefore written as an escape such as `\u0020`, which N-Triples allows.
- **A phrase between the list and the lines** made us write a second list and leave the old one. Our list is now recognized by its entries, and what stands between stays there.

The script is not part of the automatic tests, because it needs a key. It writes only to the given group, and stops if that has items of others.

## Choosing a kind of relation

Christian asked for it on 2026-12-27: the list had become too long to look through.

- **One field for everything:** users type a part of the name, choose from the list, or enter the address of any other predicate. The entry "Other …" with its second field is gone. The details of a relation have the same field.
- **Search:** each typed word must be the beginning of a word in the name, in any language, or in the short form such as `cito:cites`. Matches inside words were confusing, because they also came from names in the other language.
- **The vocabulary** is a muted badge at the right, in the list, in the field and above the relations of an item. `Vocabulary` has the field `acronym` for it. Vocabularies without one, such as those that administrators add, show their prefix.
- **The class `TermField`** extends the combo box of qooxdoo, which compares only names. The same name can occur in two vocabularies, so this field remembers the address.
