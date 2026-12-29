# Citation data

Finds out which publications cite each other, and adds this to your library as relations. The data comes from services such as [OpenCitations](../opencitations/README.md), [OpenAlex](../openalex/README.md) and [Wikidata](../wikidata/README.md), which are plugins of their own.

## What you can do

Select one or more items and choose "Find citations …" in the menu "Query" or in the menu below the table. For a single item, there is also a button on the pages "Citing" and "Cited by" of the editor.

Choose a service and click "Find citations". The window then lists citations that your library does not have yet:

- **Citations between items of your library**, in both directions. They are selected already.
- **Publications that the item cites and that are not in your library**, if you have selected a single item. You can add them with their address, such as a DOI. Two items that cite the same publication then have the same address in the [knowledge graph](../graph/README.md).

Click on a row to select it or to leave it out, then click "Add the selected relations". Nothing is stored before that.

Each new relation is of the kind "cites" and has the detail "source", which leads to the entry in the service. It appears on the pages "Citing" and "Cited by", see [Citations between items](../citation_links/README.md). You can change and remove it like any other, see [Relations](../relations/README.md).

## Good to know

- Items are recognized by their identifiers, never by title: DOI, PMID, ISBN, and lines such as `PMID: 123` or `QID: Q42` in the field "Extra". The service must know the DOI or the PMID of the selected item, or its number in Wikidata. For OpenAlex, a link to the [record](../records/README.md) there is enough.
- The number of publications outside your library that cite the items is shown, but not the publications themselves.
- If you add a publication to your library later, search again. An existing relation to its address then leads to the item.
- A relation such as "critiques" counts as a citation, so no second one is offered.
- No service knows all citations. Books and older publications are often missing. Ask several services if it matters.
- At most 500 items can be selected at once.
