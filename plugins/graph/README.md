# Knowledge graph

Makes items a part of a knowledge graph. Items and their [relations](../relations/README.md) can be exported as RDF, each item has a permanent address, relations can be edited as text, and the graph can be queried.

## Setting it up

An administrator opens the menu "Admin", "Plugins", and enters the settings of "Knowledge graph":

- **Base address of items:** the address of this installation, such as `https://library.example.org`. The export and the queries need it. Choose it carefully, because others may store the addresses of your items. Do not change it later.
- **Details of relations in Turtle:** the short form for periods, pages and the like belongs to RDF 1.2, which many programs cannot read yet. Choose `rdf:Statement` if a program reports an error.
- **Further vocabularies:** paste an ontology in Turtle, and its properties can be chosen as kinds of relations. If you need only the short form of the addresses, one line such as `@prefix foaf: <http://xmlns.com/foaf/0.1/> .` is enough.

## Export

The formats are in the menu "Export" of the toolbar and in the menu below the table if the plugin [Import and export](../import_export/README.md) is switched on, for the selected items or for all items in the table:

| Format | For |
| --- | --- |
| Turtle | People and most programs for RDF |
| JSON-LD | Programs that work with JSON |

The files contain the relations of the items and their normal fields, such as title, date, authors, journal and publisher. The terms are those of the [Bibliographic Ontology](https://www.dublincore.org/specifications/bibo/bibo/) and [Dublin Core](https://www.dublincore.org/specifications/dublin-core/dcmi-terms/). Persons, journals, publishers, archives, licenses and languages that are linked with an authority file have the address of their entry there. Notes, attachments and the field "Extra" are left out, and so are the call number and library catalog if they are only in their fields and not in the list of catalogs.

## Addresses of items

An item has the address `https://library.example.org/id/library/key`. In a browser, it opens the item after the login. Programs that ask for `text/turtle` or `application/ld+json` receive the data, if they send the session of a user who may see the library. Items in [Zotero](../zotero/README.md) have the address that Zotero gives them.

## Queries

The menu "Query" of the toolbar has the entry "Query the graph". It opens a window for questions that a search cannot answer, such as "Who cites this person?" or "Who has published together?".

1. Select an item with a linked name if the question is about a person.
2. Choose a query under "Ready-made queries", and the libraries beside it.
3. Click "Run" or press Ctrl+Enter.

A click on an item opens it, and a click on a person shows all items with this person. "Save as file" writes the results as CSV, with the addresses instead of the names. A query with `CONSTRUCT` returns triples as Turtle.

If the plugin [Questions to the graph](../graph_questions/README.md) is switched on, you can also ask in your own words.

The queries are in the language [SPARQL](https://www.w3.org/TR/sparql11-query/), and you can change them or write your own. It helps to know how the graph is made:

- **Persons, organizations, journals, publishers and places** are nodes that all items share, if the name is linked with an authority file. All links of a name stand for the same person. Begin with `?person owl:sameAs? <address>`, and any of the addresses works.
- **Archives and licenses:** `relators:rps` leads to the archive that holds an item. `dc:rights` is the license as it is entered, and `dcterms:license` leads to its entry if it is linked. `dc:language` and `dcterms:language` are the same for languages.
- **Library catalogs and call numbers:** `?item bf:heldBy ?catalog {| dcterms:identifier ?number |}`, as they are entered in the window for them.
- **Names without a link** are a node of their own in each item, because two persons can have the same name.
- **What is true only for one item** is said about the connection: `?item dcterms:creator ?person {| schema:name ?printed ; schema:position ?number |}`. For persons who have only contributed, `schema:roleName` has the role.
- **If only an authority file says** that two entries are the same, they are connected with `skos:exactMatch`.
- **What authority files know** about persons, organizations and places is there too: `schema:birthDate`, `schema:deathDate`, `schema:hasOccupation` and `schema:workLocation` (GND, dates also Wikidata), `schema:affiliation` (ORCID), `schema:location` of organizations, and `schema:addressRegion` and `schema:addressCountry` of places. The names of professions and places are in `rdfs:label`. If two files disagree, both values are there.
- **Relations** have the predicates that you see under "Edit as Turtle", and `<KEY>` is an item of the first library that you have chosen.
- **Records in databases** are connected with `schema:sameAs`, and so is the DOI as `https://doi.org/…` in lower case. If another item cites this address, a query can go from one item to the other.
- `GRAPH ?library { … }` tells in which library something is.

A query sees the present state of the libraries, can only read, and is stopped after 10 seconds. It returns 10,000 results at most. The first query to a large library takes longer, about 4 seconds for 10,000 items, because the graph is built then. It needs the base address, see above.

### Private data

Some relations are [private](../relations/README.md), and queries do not find them. Managers of a library and administrators can tick "Include private data" beside the libraries. Of several libraries, only those that you manage contribute private data. Administrators get them from all libraries that they can open. The results, and a file with them, can then contain private data.

### Who has created and changed items

Private data contain who has created each item, and who has changed it, each user with the time of the latest change:

```sparql
SELECT ?title ?name ?time {
  ?item dcterms:title ?title ; bg:modifiedBy ?user {| dcterms:date ?time |} .
  ?user foaf:name ?name
}
ORDER BY DESC(?time)
```

`bg:createdBy` leads to the one who has created the item. A user is a `foaf:OnlineAccount`. The address is the profile at Zotero if the user signs in with Zotero or has stored a key there, and otherwise the base address with `#user:` and the ID of the user. If the user gets another address, queries find only the new one, also for earlier changes. People who work only in Zotero have the address of their profile there. Libraries of Zotero without a local copy contribute nobody.

### For programs

`/api/v1/plugins/graph/sparql` follows the [SPARQL protocol](https://www.w3.org/TR/sparql11-protocol/) for GET and POST. The parameter `library` names a library, and can be there several times. The request needs the session of a user, who receives only what this user may see. Results are JSON or CSV, triples are Turtle, N-Triples or JSON-LD. With `private=true`, managers and administrators receive private data too, all others an error. The header `X-Results-Cut` tells that there are more than 10,000 results.

## Editing relations as text

Open the page "Relations" of an item and click "Edit as Turtle". The text contains all relations of the item:

```turtle
<> cito:cites <K7PQ2M4X>, </other/R3TT9WZB> ;
    dcterms:subject <http://www.wikidata.org/entity/Q45621> ;
    schema:memberOf <https://ror.org/05dxps055> {| schema:startDate "1990"^^xsd:gYear |} .
```

- `<>` is the item, `<KEY>` another item of the library, and `</library/KEY>` an item of another library.
- You need not declare the usual short forms, such as `cito:` and `dcterms:`, nor those of further vocabularies.
- What is said about a relation stands between `{|` and `|}`.
- Everything needs an address: nodes such as `[]` and lists cannot be stored.
- A mistake is reported with its line, and nothing is changed.
