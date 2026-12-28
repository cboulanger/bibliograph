# References from PDFs

Finds the references in the PDF of an item, keeps them, and adds those that you choose to your library.

The plugin does not read PDFs itself. Other plugins connect services that do. These are [GROBID](../grobid/README.md) and language models, see [References from text](../text_import/README.md). Without such a service, there is no button.

## What you can do

1. Select an item, and open the page "Citing" below the editor.
2. Click on "Extract references", and choose a service. It reads the PDF that is attached to the item. If there are several, choose one. You can also use a PDF from your computer, which is then attached to the item if the library stores files.
3. Go on with your work. Reading can take some minutes, and "Cancel" stops it.
4. Compare the list with your PDF. Click on a row to see the reference as it was printed, and where.
5. Tick what you want to have, and click on "Add the selected". New items go into the folder that is open, and your item gets the relation "cites" to all of them.

The column "State" tells what the library knows:

| State | Meaning |
| --- | --- |
| Linked | Your item has a relation to this publication. |
| In the library | The publication is there, and only the relation is missing. It is ticked at first. |
| Perhaps in the library | There is an item with a similar title. Click on the row, and decide whether it is the same. |
| Not in the library | A new item is created if you add it. |

Nothing is lost if you add only a few: the others stay in the list, and you can add them at any time.

## Good to know

- **Scanned pages:** services need the text of a PDF. If a PDF contains only images, the plugin [Text recognition](../ocr/README.md) offers to recognize the text first, and you can then go on.
- **Damaged text:** if the text of a PDF seems to be damaged, the result says so. Recognize it again, and repeat the extraction.
- **Same publications** are recognized by identifiers such as DOI. If there is none, title, year and first author are compared, and you decide.
- **"Cited by"** also lists items in whose PDFs a publication was found, even without a relation.
- **"Remove from the list"** is for mistakes of the service. It does not change your library.
- A PDF can have at most 50 MB.

## For administrators

- References that are not in a library are kept in the library "Cited references", which is created when it is needed. It contains each publication once, however many items cite it. Only administrators can open it, in the group "Administration" of the sidebar. Users see an entry only through items that they can open.
- If an item is deleted, its list is deleted too, but the entries in "Cited references" stay.
- If you switch off "Keep references that are not in the library" in the settings of the plugin, only references are listed that the library has already.
