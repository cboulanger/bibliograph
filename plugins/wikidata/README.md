# Wikidata

Links names with items in [Wikidata](https://www.wikidata.org), the free knowledge base of Wikipedia. It has persons, organizations, publishers, places, journals, licenses, languages and library catalogs, also many that no other authority file knows.

The plugin also knows citations, see below.

It adds Wikidata to the services of [Authorities](../authorities/README.md). In the editor, click `…` beside a name, choose `Wikidata`, and add the right item. You can also enter the number or the address of an item, such as `Q60025`.

## Licenses

The field "License" can be linked with licenses such as `Creative Commons Attribution 4.0 International`, and with other statements such as `public domain`. Search for the name or for the usual short form, such as `CC BY 4.0`. If the field contains an address at Creative Commons, such as `https://creativecommons.org/licenses/by/4.0/`, it finds the license too.

## Languages and library catalogs

The field "Language" can be linked by the name of the language or by its code, such as `de`, `ger` or `de-CH`. The code stays in the item.

For library catalogs, the search finds catalogs such as K10plus, databases such as PubMed or Crossref, and libraries.

## Citations

If the plugin [Citation data](../citation_data/README.md) is switched on, you can choose Wikidata there. It then finds the publications that an item cites, and those that cite it, as far as somebody has entered this in Wikidata. The item needs a DOI, a PMID, or a line such as `QID: Q42` in the field "Extra". Wikidata has far fewer citations than [OpenCitations](../opencitations/README.md), but some that are missing there. A search is fast, also for hundreds of items.

## Settings

**Language of names**: Wikidata has names in many languages, for example `Munich` and `München`. If an item has no name in this language, another one is shown. A new choice applies to names that are fetched afterwards. Names that are already known follow when they are fetched again, after 90 days.

## Good to know

- Wikidata needs no key.
- Persons are shown as `Arendt, Hannah` if Wikidata knows which part is the family name, and otherwise as Wikidata writes them, for example `Thomas Aquinas`.
- Many items name the same person or organization in ORCID, GND, ROR, GeoNames or by ISSN. A search for all items with one of these identifiers then also finds the items that are linked with Wikidata, and the window offers these identifiers as further links.
- Everybody can edit Wikidata, so check whether the item is the right one.
- Wikidata limits the number of requests. If it has received too many, wait a moment and search again.
