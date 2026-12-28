# References from text

Finds references in a bibliography, in footnotes or in a PDF with a language model, and adds them to your library.

## What you can do

1. Choose "From text or a PDF …" in the menu "Import".
2. Paste a text, or choose a PDF. For a PDF, you can enter the pages, such as `12-15`.
3. Press "Find references". This can take some minutes.
4. Compare the list with your text. Click on a row to leave it out.
5. Press "Add the selected ones to the library". They go into the folder that is open.

Nothing is stored in the library before the last step.

If the entry is missing in the menu, an administrator has not allowed language models for this library, see [Language models](../inference/README.md).

## References of an item

If the plugin [References from PDFs](../reference_extraction/README.md) is on, "Extract references" on the page "Citing" has the entry "Language model". It reads the PDF that is attached to an item, and lists what the item cites.

- "Place" is the page of the PDF, and beside the list you see the text around the title, so that you can compare. If both are missing, the title is not printed like this in the PDF, so check it carefully.
- The whole PDF is read, not only the bibliography. For an article this means dozens of requests, which can cost money. To read only some pages, use the menu "Import".
- Scanned pages need [text recognition](../ocr/README.md) first.

## Good to know

- The text is sent to the provider of your language model. You choose the model in "Settings".
- Language models make mistakes. They can miss a reference or mix up two.
- A DOI, ISBN or address is taken over only if it is in your text, because models invent them. For scanned pages this cannot be checked, so they are left out.
- Names and journals are not linked with authority files.
- Short citations such as "Smith 1990, p. 5" are left out.
- Scanned pages without text need a model that reads PDFs, such as those of Anthropic and Google.
- A text can have 200,000 letters. For a longer PDF, enter the pages of the bibliography.
- Models that think before they answer need several minutes for a page. Others do it in seconds, often just as well.
