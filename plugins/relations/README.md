# Relations

Connects items with each other, with entries of authority files and with anything else that has an address. Each relation says what kind it is, such as "cites", "is a translation of" or "is part of". Together, they make the library a part of a knowledge graph.

## What you can do

Select an item, and click "Relations" below the editor.

- **Add a relation:** click "Add relation", choose its kind, and search for the other item. You can also drag items from the table to the page.
- **Relate an item to something else:** choose an entry in an authority file, such as a person in the GND, or enter an address or a text.
- **State the time** in which a relation is true with "from" and "until". A year or month is enough. Write `1990?` if a date is uncertain and `1990~` if it is approximate.
- **Follow a relation:** a click on the other item opens it, also in another library.
- **See what refers to an item:** "Linked from" lists the relations that others have with it. Edit them in the other item.

## Kinds of relations

| Vocabulary | For |
| --- | --- |
| [Dublin Core](https://www.dublincore.org/specifications/dublin-core/dcmi-terms/) | Related items, parts, versions, replacements, subjects and places |
| [CiTO](https://sparontologies.github.io/cito/current/cito.html) | Reasons for a citation, such as "cites as evidence" or "refutes" |
| [Schema.org](https://schema.org) | Translations |

For all others, choose "Other …" and enter the address of the predicate in any ontology. With the plugin [Knowledge graph](../graph/README.md), administrators can add vocabularies.

## Good to know

- If two people change the relations of an item at the same time, both changes are kept.
- If the other item is deleted, the relation stays until you remove it.
- Whoever cannot open the library of the other item sees only that there is a relation.
- If you copy several items to another library, the relations between them then connect the copies.
- Libraries in [Zotero](../zotero/README.md) have no relations yet.
- The authority files come from the plugin [Authorities](../authorities/README.md). Without it, enter addresses instead.
