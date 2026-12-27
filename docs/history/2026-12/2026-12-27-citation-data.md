# Citation data

**Date:** 2026-12-27. Christian asked whether WikiCite will last as a source of citation data, and then for a plugin for OpenCitations and citation data from the plugin `wikidata`.

## Which source

| | Wikidata (WikiCite) | OpenCitations |
| --- | --- | --- |
| Citations in December 2026 | about 315 million | more than 2.5 billion |
| Who keeps it going | Volunteers. The grant ended in 2021 | University of Bologna, members and grants |
| Future | Open. On 2 December 2026, the [discussion about scholarly articles in Wikidata](https://meta.wikimedia.org/wiki/Talk:Wikimedia_Deutschland/Plan_2026) had not begun | Funding not secured for good, as far as we could find out |

So OpenCitations is the main source and Wikidata an addition. Nothing depends on either: a third service is one more plugin.

## Decisions

- **A third plugin, `citation_data`, does what both have in common:** the window, the comparison with the library, and the new relations. The services provide `CitationSources`, as `crossref` provides `ItemSources` for `sources`. `wikidata` does not require it, so its links for names work without it.
- **A citation is a relation "cites" (CiTO)** as in the plugin `relations`, not a new kind of data. The graph, its queries, the export and Zotero have it at once.
- **The detail "source" names the evidence:** the entry in the index of OpenCitations, or the item in Wikidata that has the property.
- **The user decides before anything is stored.** Citations between items of the library are selected at first, because they rest on identifiers.
- **Only identifiers are compared, never titles.** The ISBN of a chapter does not count, because it is that of the book.
- **Publications outside the library are listed only for a single item, and only those that it cites.** They are stored as an address such as `https://doi.org/…`. A hundred items would have thousands of them. If the publication comes into the library later, a new search moves the relation to its item, and keeps its details.
- **A more specific relation counts as a citation,** so "critiques" is not joined by "cites".
- **Wikidata is asked with SPARQL,** not with the interface that the plugin uses for names. One query answers for a hundred items, while the other interface needs several requests for each and soon refuses more. We use the new query service (`query-next.wikidata.org` and `query-scholarly-next.wikidata.org`), because the old one is announced only until 30 June 2027. Both graphs are asked: articles are in one, books in the other.
- **OpenCitations is asked for three publications at a time,** to stay below 180 requests in a minute.

## Tried with the real services

On 2026-12-27, with public DOIs:

- OpenCitations did not answer one request within 20 seconds, and answered the same one in under a second later. A single publication therefore no longer ends the search for all others; the window names it.
- The article on the structure of DNA is cited by 11,679 publications in OpenCitations. Above 10,000, they are not compared.
- The query service of Wikidata refused a query of 78,000 letters, and answered one of 26,000. Addresses are written in short form, and items are divided into groups of 2,000.

## Not included

- Adding publications that are not in the library as new items. The window "Other services" finds them by DOI.
- A list of the publications outside the library that cite an item. Only their number is shown.
- Items in Wikidata are not found by ISBN, because Wikidata writes ISBNs with hyphens.
