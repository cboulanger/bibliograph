# Relations

Connects items with each other, with entries of authority files and with anything else that has an address. Each relation says what kind it is, such as "cites", "is a translation of" or "is part of". Together, they make the library a part of a knowledge graph.

## What you can do

Select an item, and click "Relations" below the editor.

- **Add a relation:** click "Add relation", choose its kind, and search for the other item. To find a kind quickly, type a part of its name, or the name of a vocabulary such as `cito`. The badge at the right shows the vocabulary. You can also drag items from the table to the page.
- **Relate an item to something else:** choose an entry in an authority file, such as a person in the GND, or enter an address or a text.
- **Say more about a relation** with "Add detail", for example on which page of the other item a citation points to, when a relation is true, or where you know it from. A relation can have any number of details.
- **Follow a relation:** a click on the other item opens it, also in another library.
- **See what refers to an item:** "Linked from" lists the relations that others have with it. Edit them in the other item.
- **Fold a kind of relation** with a click on its heading. "cites" is folded at first if the plugin [Citations between items](../citation_links/README.md) is on, because it lists citations on pages of their own. The same applies to "is the same as" and the plugin [Locations](../locations/README.md).

## Kinds of relations

| Vocabulary | For |
| --- | --- |
| [Dublin Core](https://www.dublincore.org/specifications/dublin-core/dcmi-terms/) | Related items, parts, versions, replacements, subjects and places |
| [CiTO](https://sparontologies.github.io/cito/current/cito.html) | Reasons for a citation, such as "cites as evidence" or "refutes" |
| [Schema.org](https://schema.org) | Translations |
| [BIBFRAME](https://id.loc.gov/ontologies/bibframe.html) | Libraries and catalogs that have the item, with the call number as detail. The editor has a [window](../references/README.md) for them |
| [OWL](https://www.w3.org/TR/owl2-overview/) | Other entries for the same thing, such as the original of an item that was copied in Zotero |

### Details

| Detail | Meaning |
| --- | --- |
| Page, chapter, section, volume, other place | The place in the other item, as in a citation: "A cites B, page 4" |
| From, until | The time in which the relation is true. A year or month is enough. Write `1990?` if a date is uncertain and `1990~` if it is approximate |
| Source | Where the information comes from, as text or address |
| Note | Anything else |
| Name shown | How the editor names a library catalog |
| Call number | In the library catalog to which the relation points |

### Others

For all other kinds of relations and details, enter the address of the predicate in any ontology instead of a name, or its short form such as `cito:likes`. With the plugin [Knowledge graph](../graph/README.md), administrators can add vocabularies.

## Good to know

- If two people change the relations of an item at the same time, both changes are kept.
- If the other item is deleted, the relation stays until you remove it.
- Whoever cannot open the library of the other item sees only that there is a relation.
- If you copy several items to another library, the relations between them then connect the copies.
- In libraries of [Zotero](../zotero/README.md), other users of the library see the relations there too. "Is related to" is the same as "Related" in Zotero.
- The authority files come from the plugin [Authorities](../authorities/README.md). Without it, enter addresses instead.
