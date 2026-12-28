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

### Complete the references with databases

What a service reads from a PDF often has gaps and mistakes. "Find records" below the list looks up all references that are not in your library in databases such as OpenAlex and the catalogues of libraries. Go on with your work in the meantime. "Cancel" stops the search, and what was found stays.

The column "Record" shows the result:

| Record | Meaning |
| --- | --- |
| Name of a database | The reference has the data of the record there, because the match is certain or somebody has confirmed it. The text as printed stays. |
| Suggestion | There are records that could be right. Click on the row, compare them with the printed text, and choose "This is it" or "None of these". |
| Not found | No database has it. After 90 days, "Find records" asks again. |
| Not searched | A search needs a DOI or ISBN, or title and author. |
| Empty | Not all databases were asked yet. The next search goes on there. |

"Suggestions" above the list shows only what you have to decide. If a match is wrong, click on the row and on "Undo the match": the reference gets back what was read from the PDF. If you add a reference with a record, the new item has its data and a link to it, see [Records in databases](../records/README.md).

Many references in footnotes are laws, decisions, archival documents or short forms. Databases do not have them, so do not expect a record for each row.

## Good to know

- **Scanned pages:** services need the text of a PDF. If a PDF contains only images, the plugin [Text recognition](../ocr/README.md) offers to recognize the text first, and you can then go on.
- **Damaged text:** if the text of a PDF seems to be damaged, the result says so. Recognize it again, and repeat the extraction.
- **Same publications** are recognized by identifiers such as DOI. If there is none, title, year and first author are compared, and you decide.
- **"Cited by"** also lists items in whose PDFs a publication was found, even without a relation.
- **Your decisions about records count for all** who cite the same publication, also in other libraries.
- **What is sent:** the databases receive the DOI or ISBN, or author, title and year. They never receive the PDF or the printed text, and only after a click, unless an administrator has decided otherwise.
- **"Remove from the list"** is for mistakes of the service. It does not change your library.
- A PDF can have at most 50 MB.

## For administrators

- References that are not in a library are kept in the library "Cited references", which is created when it is needed. It contains each publication once, however many items cite it. Only administrators can open it, in the group "Administration" of the sidebar. Users see an entry only through items that they can open.
- If an item is deleted, its list is deleted too, but the entries in "Cited references" stay.
- If you switch off "Keep references that are not in the library" in the settings of the plugin, only references are listed that the library has already.
- "Find records" asks the databases that have a tick in the settings of [Records in databases](../records/README.md), in their order. Without any, there is no button. Each database gets only one question at a time from the whole installation.
- If you switch on "Find records after each extraction", the search starts by itself. It is switched off at first, because it sends data to other services, and some of them have daily limits.
