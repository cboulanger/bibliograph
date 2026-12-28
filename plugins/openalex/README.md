# OpenAlex

Finds publications in [OpenAlex](https://openalex.org), an open index of scholarly works of all kinds, also of many without a DOI.

The plugin adds OpenAlex to the window of [Search in other services](../sources/README.md). Search there with words from the title, names, or a DOI. Items can also be linked and compared with their [records](../records/README.md) in OpenAlex.

## Citations

If the plugin [Citation data](../citation_data/README.md) is switched on, you can choose OpenAlex there. It then finds the publications that an item cites, and those that cite it. The item needs a DOI, a PMID, or a link to its [record](../records/README.md) in OpenAlex. With such a link, publications without a DOI are found too, for example many books.

## Settings

OpenAlex works without a key. With a [free key](https://openalex.org/settings/api), it allows ten times as many requests each day. A search for citations needs several of them. Enter the key in the plugin manager.

## Good to know

- OpenAlex supplies each name as one text, so the family name can be wrong if a name has several parts. Please check such names.
- The identifiers of persons are those that OpenAlex has recognized, which can be wrong too. The printed name stays as it is.
- OpenAlex shows at most the first 10,000 results of a search.
- If more than 5,000 publications cite an item, they are not compared with your library. What the item itself cites is found all the same.
- OpenAlex joins the versions of a publication, so a citation can come from the preprint or from the published article.
