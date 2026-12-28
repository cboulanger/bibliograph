# From PDFs and bibliographies

Bibliograph can read the references that are printed in a text. This needs a service that an administrator has set up: a language model or GROBID.

## A bibliography as text

For a list that you can copy, such as the bibliography of an article:

1. Choose "From text or a PDF …" in the menu "Import".
2. Paste the text, or choose a PDF and enter the pages.
3. Press "Find references", and wait. This can take some minutes.
4. Compare the result with the text, and leave out what is wrong.
5. Press "Add the selected ones to the library".

See [References from text](../../plugins/text_import/README.md).

## What an item in your library cites

If the PDF of a publication is attached to its item:

1. Select the item, and open the page "Citing" below the editor.
2. Click on "Extract references", and choose a service.
3. Go on with your work until the list appears.
4. "Find records" completes the references with data from databases.
5. Tick what you want to have, and click on "Add the selected".

The new items are then connected with the publication that cites them. See [References from PDFs](../../plugins/reference_extraction/README.md).

## Check the result

Language models and GROBID make mistakes: they miss references, mix up two, or read a name wrongly. Always compare the list with the printed text.

If nothing is found, the PDF may be a scan without text. Then [recognize the text](notes-and-files.md#scanned-pdfs) first.
