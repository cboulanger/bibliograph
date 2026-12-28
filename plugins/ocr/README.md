# Text recognition

Recognizes the text of scanned PDFs, so that you can search and copy it, and so that other plugins can read it, for example to find the [references](../reference_extraction/README.md). It uses [OCRmyPDF](https://ocrmypdf.readthedocs.io) and [Tesseract](https://github.com/tesseract-ocr/tesseract).

## What you can do

1. Select an item, open the page "Attachments" below the editor, and select a PDF.
2. Click on "Recognize text …" below the list.
3. Choose the languages of the document. The language of the item is chosen at first. Each further language makes the recognition slower and a little less exact, so choose only what is there.
4. Go on with your work. The progress is shown below the list, and the button beside it stops the recognition. Only one PDF is read at a time, so yours may have to wait.

The PDF with the text then takes the place of the old one. The pages look the same, and the text lies invisibly on them.

| Choice | Meaning |
| --- | --- |
| Replace a text that the PDF has already | Otherwise nothing happens to a PDF with a good text. Choose this if searching or copying gives wrong words. |
| Keep the old file as a further attachment | Its name gets the addition "(original)". |

## Good to know

- If somebody else changes the file while its text is recognized, nothing is overwritten: the result becomes a further attachment, with the addition "(text)".
- Pages are not turned or straightened, because marks and notes in the PDF would be in the wrong place then.
- If a PDF has a damaged text, the pages stay sharp if possible. Otherwise they are turned into images.
- A digital signature of the PDF is not valid any more.
- Files on the web that are only linked, and libraries that do not store files, have no button.

## For administrators

- The server needs the program `tesseract` with the languages that your users need, and `ghostscript` for PDFs with a damaged text. On Debian and Ubuntu: `apt install tesseract-ocr tesseract-ocr-deu ghostscript`, with one package for each language.
- Without `tesseract`, the plugin does not start, and the plugin manager says why. After you have installed it or further languages, switch the plugin off and on again.
- Everything happens on your server. No file is sent elsewhere.
