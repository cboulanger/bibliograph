# Graph queries

**Date:** 2026-12-27. The spec was reviewed and approved on the same day. What was decided while building it is at the end.

**References stay flat records in the database. In the graph, everything that several items can share becomes a node: people, organizations, journals, places and other items.** What describes only one item, such as title, volume or pages, stays a plain value of that item. The graph is a copy that is calculated from the records, so nobody edits it and it can always be rebuilt.

Three points matter most:

- **A person is one node, whatever they are linked with.** Today's export takes the first link of a name as the node. If one item has ORCID first and another the GND, one person falls apart into two. In a test with synthetic data, a simple query found only 5,643 of 10,584 works.
- **The printed name belongs to the authorship, not to the person.** It uses the same mechanism as "A cites B, page 4".
- **SPARQL runs in a separate process.** Oxigraph has no time limit for queries and can open connections to other servers. Both have to be prevented.

This is step 4 of the [spec for relations](2026-12-26-relations.md).

## Starting point

| Data | Stored as | In today's RDF export |
| --- | --- | --- |
| Fields of a reference | Texts, in the fields of Zotero | Values of the item, with BIBO and Dublin Core |
| Names of people | Role, printed name, up to 20 links | A node: the first link, or one without an address |
| Journal, publisher, place | Text, up to 20 links | A node, in the same way |
| Relations | Triples with qualifiers | The same triples |
| Entries of authority files | Name, kind, a note as text, identifiers in other files | Only their addresses |
| Entries of a library's own | Name, kind, note, address `urn:uuid:…` | Only their addresses |

The export already divides a reference into nodes and values. That is enough for passing on data, but queries need more:

- **The node depends on the order of the links,** which only decides which name is shown.
- **Printed names pile up at the person.** "J. Smith" and "Jane Smith" both become names of the entry, and it is lost which item printed which.
- **Some roles are lost.** A composer or an interviewer becomes a "contributor".
- **What the authority files know is missing,** even the name of the entry.

## Reference data

### Flat or divided

| Model | What a query can do | Assessment |
| --- | --- | --- |
| Flat: every field is a value of the item, authors as text | Filter and count items, follow relations between items | Adds little to the search that exists. Two people with the same name cannot be told apart |
| Divided: shared things are nodes, the rest are values | In addition, follow people, journals and places from item to item | **Recommended** |
| Works, editions and copies as separate nodes, as in BIBFRAME | In addition, bring together all editions of a work | A Zotero record does not say which work it belongs to. We would have to guess |

The database keeps the flat record in all cases. It has to match Zotero's fields exactly, and citations need the printed form. Storing triples instead would make every change of a reference more complicated and gain nothing for queries.

### What becomes a node

The rule: a node is what another item can also refer to, or what has details of its own.

| Part of a reference | In the graph |
| --- | --- |
| The item | A node with its permanent address |
| Authors, editors and others | A node for each person or organization |
| Journal, publisher, place | A node |
| Book of a chapter, series, conference | A node without an address, one for each item |
| Title, abstract, volume, issue, pages, edition | A value |
| Date | A value with a type if it is a year, month or day, otherwise a text |
| DOI, ISBN, PMID | A value. The same DOI in two items does not make them one node |
| Tags | A value |
| Notes, attachments, "Extra", items in the trash | Left out |

- **A chapter and its book** are only connected if somebody relates the two items. The ISBN alone is not reliable, because volumes and editions share it.
- **Names without a link** become a node for each item, never shared. Two people called "A. Smith" would otherwise be one, and counts would be wrong without anybody noticing.

### Authorship with details

The link between item and person carries what is true only for this item: the printed name, the position and, if necessary, the role. Relations already use this form, so there is nothing new to learn.

```turtle
<K7PQ2M4X> a bibo:AcademicArticle ;
    dcterms:title "Theory of cracked pots" ;
    dcterms:issued "1998"^^xsd:gYear ;
    bibo:volume "12" ;
    dcterms:creator <http://www.wikidata.org/entity/Q5879>
        {| schema:name "J. W. Goethe" ; schema:position 1 |} ;
    dcterms:creator _:b2
        {| schema:name "A. Smith" ; schema:position 2 |} ;
    dcterms:isPartOf <urn:issn:1234-5679>
        {| schema:name "J. Crack. Pots" |} ;
    cito:cites <R3TT9WZB> .

_:b2 a foaf:Person ; foaf:name "A. Smith" .

# From the authority files and the links of names
<http://www.wikidata.org/entity/Q5879> a foaf:Person ;
    foaf:name "Goethe, Johann Wolfgang von" ;
    owl:sameAs <https://d-nb.info/gnd/118540238> .
<urn:issn:1234-5679> a bibo:Journal ;
    dcterms:title "Journal of Cracked Pots" .
```

Simple queries ignore the details and see only "item, creator, person". The export keeps its present form, because JSON-LD and older programs would need six more triples for each author. It only takes over the choice of the node.

## People, organizations and authority files

### One node for each person

A name can have several links, and different items can use different ones. There are three ways to deal with this:

| Way | Finds everything | Counts correctly | Assessment |
| --- | --- | --- | --- |
| The first link is the node, as in today's export | Only if the query follows all `owl:sameAs`, which took 4.5 seconds instead of 0.03 | No, one person appears several times | Not suitable |
| The item points to every link | Yes | No, an author with two links counts twice | Not suitable |
| One link stands for all of them, the others refer to it | Yes | Yes | **Recommended** |

The address that stands for a person is the first in alphabetical order. It does not depend on the order in an item or on which name is shown. Addresses in relations are replaced in the same way. A query can start with any of the addresses:

```sparql
# Who cites this person most often?
SELECT ?name (COUNT(DISTINCT ?item) AS ?items) WHERE {
  ?author owl:sameAs? <https://d-nb.info/gnd/118540238> .
  ?work dcterms:creator ?author .
  ?item cito:cites ?work ; dcterms:creator ?citing .
  ?citing foaf:name ?name .
} GROUP BY ?name ORDER BY DESC(?items)
```

### Who may say that two entries are the same

| Source | In the graph | Effect |
| --- | --- | --- |
| A user has linked one name with both entries | `owl:sameAs` | They become one node |
| Only an authority file says so | `skos:exactMatch` | They stay two nodes. A query can follow the connection |

This follows two decisions that exist already. Suggestions of authority files never become links by themselves. "Show all items" uses them, but only one step far, because one mistake in a file could otherwise join many people. A ready-made query lists the pairs that a user could still link.

If a user links the wrong entry, two people become one in the graph of this library. Removing the link separates them again.

### What the graph knows about an entry

- **Now:** kind, name, note, and the identifiers in other files. The name comes from the authority file. A name that the library itself has given is added as `skos:altLabel`.
- **The library's own entries** have the address `urn:uuid:…` and are only in the graph of this library.
- **Journals, publishers and places** work in the same way as people.
- **Subjects:** a relation such as "is about" can point to an entry of the GND or Wikidata. It is the same node as the person who has written another item, so that "works by and about" is one query.

### Facts from the authority files

Dates of life, professions and places exist today only as a text in the note. Queries such as "authors born before 1900" need them as triples. Therefore, an entry gets a list of statements, in the same form as those of an item:

| File | Facts that can become triples |
| --- | --- |
| GND | Born, died, profession, place of activity |
| Wikidata | Born, died. More properties can be chosen later |
| ORCID | Institutions, only as names |
| ROR | Place and country |
| GeoNames | Region and country |

These services are asked already, so there are no additional requests except for entries that are stored without the facts. The facts are only read, never edited. This is a step of its own, because the graph is useful without it.

## The graph and its queries

### A copy in a separate process

Oxigraph 0.5.14 runs inside a Python process. In tests, it showed three properties that decide the design:

| Observation | Consequence |
| --- | --- |
| A query has no time limit and cannot be stopped | A separate process for queries, which is ended and started again after 10 seconds |
| `SERVICE` in a query really sends requests to other servers, also inside our network | The process may not open any connections. With a limit of zero new files, the request failed and normal queries still worked |
| Two graphs with the same triple return it twice | What is known about an entry may exist only once in a query, see below |

- **The graph is in memory.** It is built when somebody opens the first query, and dropped after a while without use. On disk, it needed less memory, but some queries took six times as long, and the process would need to open files.
- **Changes** arrive through the version of the library, as in every synchronized copy. If somebody changes a link, all items with this person are described again.
- **It is never backed up,** because it can be calculated at any time.

Measured with 50,000 synthetic items, 20,000 people and 1.4 million triples:

| Task | In memory | On disk |
| --- | --- | --- |
| Build the graph | 17 s | 22 s |
| Space | 508 MB | 183 to 367 MB |
| All works of a person, by any address | 0.03 s | 0.03 s |
| Most frequent authors | 0.1 s | 0.3 s |
| Who cites a person | 0.1 s | 0.3 s |
| All printed names of a person | 0.4 s | 2.8 s |
| Pairs of co-authors in the whole library | 0.2 s | 0.8 s |

The person in these queries has 10,584 works, far more than anybody in a real library.

### Libraries and rights

- **Each library has its own graph.** A query names the libraries it wants, and sees only those that the user may open. The test showed that `FROM` and `GRAPH` in the text of a query cannot get around this.
- **Several libraries in one query:** nothing is distributed and merged afterwards. All graphs are in one Oxigraph store, and those of the chosen libraries are treated as a single graph. A path can therefore cross libraries: an item in A cites one in B, whose author also appears in C. The price is memory, about 10 MB for 1,000 items. A library is loaded when it is first queried.
- **What is known about entries exists only once in a query,** so that a query over several libraries does not count it twice. How this is done was changed while building, see the end.
- **Links between libraries:** if two libraries have joined different entries of a person, a query over both can find two nodes. `owl:sameAs` connects them.
- **Only reading** is a decision and not a limit of Oxigraph, which supports SPARQL Update. The graph is a copy, so a change there would be lost, unless changed triples were translated back into records. For relations this is possible, as they are stored as triples: an update could later change those of many items at once, through the same path as the editor. For normal fields it often has no clear result. If somebody deletes the triple "creator", does the author disappear, or only the link with the GND?

### For users

- **A window "Query the graph"** has the text of the query, the choice of libraries and a table with the results. Items and people in it can be clicked.
- **Ready-made queries** fill in the text, for example "who cites this person", "works by and about", "co-authors" and "names that could be linked". Nobody has to begin with SPARQL.
- **Results** can be saved as CSV, and as Turtle for `CONSTRUCT`. At most 10,000 rows are returned.
- **A route for programs** follows the [SPARQL protocol](https://www.w3.org/TR/sparql11-protocol/). It needs the session of a user, as the server has no tokens for programs yet.

## Steps

1. **Model:** one node for each person, details of authorship, names from the authority files. The export takes over the choice of the node.
2. **Queries:** the separate process, updates, rights and the route.
3. **Window:** text, results and ready-made queries.
4. **Facts from authority files** as triples.

Steps 1 to 3 belong together, step 4 can follow at any time. Everything stays in the plugins `graph` and `authorities`. `graph` works without `authorities`, but then has only the printed names.

## Decisions of the review

| Question | Decision | Alternative |
| --- | --- | --- |
| Do references stay flat records, with the graph as a calculated copy? | Yes | Store triples only: every change and the exchange with Zotero become more complicated |
| When do two entries become one person? | Only when a user has linked one name with both | Also when an authority file says so: finds more, but its mistakes join people |
| Can a query cover several libraries? | Yes | One library at a time |
| Are facts such as dates of life part of it? | Yes, as step 4 | Leave them out: queries know only names and links |

## Later

- **Questions in normal language** that a language model turns into SPARQL. This was added on the same day, see [below](#questions-in-natural-language).
- **Folders** in the graph, to limit a query to one of them.
- **A picture of the graph** around an item or a person.
- **Queries that include Wikidata itself.** This needs a controlled exception from the ban on connections.

## Limits of this check

The times come from synthetic data and the present code of the export, not from a real library. The limit on connections was tested on Linux only. `schema:name` and `schema:position` were looked up at [schema.org](https://schema.org/position). The terms for facts from authority files are described [below](#facts-from-authority-files).

## What was built

Steps 1 to 3. Step 4 is described [below](#facts-from-authority-files). The code is in the plugin `graph`: `describe.py` and `entries.py` make the triples, `copies.py` keeps them up to date, `process.py` and `worker.py` run the queries, and `queries.py` writes the results.

Decisions made while building:

- **No common graph for facts from authority files.** Each library has a second graph with what is known about its entries. If a query covers several libraries, these graphs are merged for this query. Nothing is found twice, as planned, but nobody learns any more which entries are linked in libraries that they may not open.
- **A query runs in a copy of the process** (`fork`), which the system makes at once. It has a time limit of the system, 1 GB of memory and no right to open files or connections. If it is stopped, the graphs stay, so the next query need not build them again. This needs Linux or macOS. On macOS, there is no limit for the memory.
- **The worker is a script without imports from Bibliograph,** started with `subprocess`. It gets only triples and queries, and no access to the database or to secrets.
- **Changes** come from `changes()` of the library before each query, and names from `NamesChanged`. If a link connects or separates entries, the items with them are described again. If a note has changed, the item above it is described again too, because Zotero keeps relations in a note.
- **IDs of statements** are not in the graph, because copies of an item can have the same ones.
- **Prefixes** need not be declared, and `<KEY>` is an item of the first library.
- **Results are never cut silently:** the window says so, and programs get the header `X-Results-Cut`.

Measured with the real code and 10,000 synthetic items with 187,000 triples: 3.9 seconds for the first query, 0.1 seconds for later ones, and 0.2 seconds after somebody has changed the links of an item.

## Questions in natural language

Christian asked for it on 2026-12-27: if the plugin `inference` is switched on, the window has a page that translates questions into SPARQL. It is the plugin `graph_questions`.

- **A plugin of its own,** as `text_import`, because it needs `inference` and `graph` works without. `graph` has the extension point `queryPages` and the action `ask` for it. The page appears only in libraries for which an administrator allows language models.
- **Only the question is sent,** with a description of the graph, the predicates of the installation and examples. The model therefore does not know which names there are, and compares words of names.
- **The query runs at once,** because it can only read. The model says in one sentence how it has understood the question, and the query is on the page "SPARQL".
- **Mistakes:** if the server refuses the query, the model gets the message and can correct it once. Small models sometimes write only the sentence, and are asked a second time.
- **The examples are tested** against the real graph, so the description cannot become wrong unnoticed.
- `relations` now provides its vocabularies through the interface `Vocabularies`, so that other plugins see them too.

Tried on 2026-12-27 with twelve questions in German and English about three synthetic items, on the service Chat AI of the GWDG. After changes to the description, a small model (`qwen3-30b-a3b-instruct-2507`) translated all ten questions that have an answer correctly in 2 to 5 seconds, and refused the two others. A large one (`mistral-large-4-1t-a52b`) gave correct answers to the eight questions that it finished in the time of the test, but needed 12 to 56 seconds. This is a small sample, and real libraries will show more cases.

## Facts from authority files

Step 4, built on 2026-12-27. An `AuthorityRecord` has a list `facts` with statements, `authorities` stores them, and `graph` adds them to its graph of the entries.

| Fact | Predicate | From |
| --- | --- | --- |
| Born, died | `schema:birthDate`, `schema:deathDate` | GND, Wikidata |
| Profession | `schema:hasOccupation`, an entry of the GND | GND |
| Place of activity | `schema:workLocation`, an entry of the GND | GND |
| Institution | `schema:affiliation`, a text | ORCID |
| Seat of an organization | `schema:location`, an entry of GeoNames or the GND | ROR, GND |
| Region and country | `schema:addressRegion`, `schema:addressCountry`, texts | GeoNames, ROR |

- **The terms are those of schema.org,** because the graph uses it already for the details of authorship, and one vocabulary covers all facts. They were compared with the published list. schema.org intends the last two for a postal address, but accepts texts, and a query is much simpler if the place has them itself.
- **Professions and places are nodes** with the address that the file states, and `rdfs:label` has their name. If items mention the same place, it is the same node, and keeps its name from there. A click on a profession in the results opens its entry, because no item mentions it.
- **Dates** become values with a type only if they are a year, month or day. "ca. 1700" and years before the common era are left out; the note still has them where it did before.
- **Wikidata's dates in the Julian calendar** are cut to the year, because the day would be wrong in the calendar that RDF expects.
- **If two files disagree** about a person, both values are in the graph. The ready-made query therefore takes the earlier date.
- **Entries that are stored already** are fetched once more in the background after the update. Until then, their facts are missing.
- **Facts are not in the RDF export,** which contains what the library itself says.

The answers of the GND were checked only against its [published list of fields](https://github.com/hbz/lobid-gnd/blob/master/conf/context.jsonld) and with test data, because the service cannot be reached from the environment in which this was built. It was replaced on the same day, see [GND from the German National Library](2026-12-27-gnd.md).

The description for the language model contains the facts too. The names of professions in the GND are German, so it tells the model to search for the German word. The small model of the test above did this only after one of the examples showed it.
