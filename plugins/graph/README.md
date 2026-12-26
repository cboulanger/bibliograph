# Knowledge graph

Makes items a part of a knowledge graph. Items and their [relations](../relations/README.md) can be exported as RDF, each item has a permanent address, and relations can be edited as text.

## Setting it up

An administrator opens the menu "Admin", "Plugins", and enters the settings of "Knowledge graph":

- **Base address of items:** the address of this installation, such as `https://library.example.org`. The export needs it. Choose it carefully, because others may store the addresses of your items. Do not change it later.
- **Details of relations in Turtle:** the short form for periods, pages and the like belongs to RDF 1.2, which many programs cannot read yet. Choose `rdf:Statement` if a program reports an error.
- **Further vocabularies:** paste an ontology in Turtle, and its properties can be chosen as kinds of relations. If you need only the short form of the addresses, one line such as `@prefix foaf: <http://xmlns.com/foaf/0.1/> .` is enough.

## Export

The menu below the table has the entry "Export" if the plugin [Import and export](../import_export/README.md) is switched on. It offers the selected items, or all items in the table, in two formats:

| Format | For |
| --- | --- |
| Turtle | People and most programs for RDF |
| JSON-LD | Programs that work with JSON |

The files contain the relations of the items and their normal fields, such as title, date, authors, journal and publisher. The terms are those of the [Bibliographic Ontology](https://www.dublincore.org/specifications/bibo/bibo/) and [Dublin Core](https://www.dublincore.org/specifications/dublin-core/dcmi-terms/). Persons, journals and publishers that are linked with an authority file have the address of their entry there. Notes, attachments, call numbers and the field "Extra" are left out.

## Addresses of items

An item has the address `https://library.example.org/id/library/key`. In a browser, it opens the item after the login. Programs that ask for `text/turtle` or `application/ld+json` receive the data, if they send the session of a user who may see the library. Items in [Zotero](../zotero/README.md) have the address that Zotero gives them.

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
