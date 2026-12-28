# Citations from OpenAlex

**Date:** 2026-12-28. Christian missed OpenAlex among the services of "Find citations …". It is the third one, after OpenCitations and Wikidata, see [Citation data](2026-12-27-citation-data.md).

## Decisions

- **The plugin `openalex` provides `CitationSources` itself,** as `wikidata` does. It does not require `citation_data`.
- **A work in OpenAlex is an identifier of its own,** `openalex:W42` in `WorkId`. Many works there have neither a DOI nor a PMID, among them books, and would be lost otherwise. Outside the library, such a publication is stored as `https://openalex.org/W42`.
- **A link of an item to its record in OpenAlex counts as this identifier** (`schema:sameAs`, see [Records](2026-12-27-records.md)). An item without a DOI can be asked for and recognized once its record is linked. OpenCitations supplies these numbers too, so its answers also match such items.
- **The evidence is the record of the work that cites,** because it contains the list.
- **Twenty items are asked for together:** which works they are, what they cite, and what cites them. For a few items these are about four requests. Without a key, the number of requests in a day is small.
- **Above 5,000 publications that cite an item, they are not compared.** This would be more than fifty requests.
- **OpenAlex is selected at first in the window,** because the services are sorted by name.
- **Numbered pages instead of a cursor.** OpenAlex refuses to continue a list with a cursor if there is no key (`API key required for cursor paging`). Numbered pages end after 10,000 results, so items are divided into groups that at most 8,000 publications cite.

## Tried with the real service

On 2026-12-28, with public DOIs and without a key:

- For four articles, one of them cited by 38,999 publications, 29 requests took less than seven seconds. All 2,195 publications that cite one of them were found, none twice.
- 114 of the 2,564 citations lead to works without a DOI or a PMID.
- The article on the structure of DNA is cited by 20,117 publications in OpenAlex, and by 11,679 in OpenCitations.
