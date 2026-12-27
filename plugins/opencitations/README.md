# OpenCitations

Finds citations in [OpenCitations](https://opencitations.net), an open index of more than two billion citations, which is maintained at the University of Bologna. Its data comes from Crossref, PubMed and others.

The plugin adds OpenCitations to the window of [Citation data](../citation_data/README.md).

## Settings

OpenCitations works without a key. It asks its users for a free [access token](https://opencitations.net/accesstoken), because it needs to show how much it is used. Enter the token in the plugin manager.

## Good to know

- An item needs a DOI or a PMID.
- Each item takes about a second. If OpenCitations does not answer for one of them, the window says so and continues with the others.
- If more than 10,000 publications cite an item, they are not compared with your library. What the item itself cites is found all the same.
- Monographs and critical editions are often missing.
