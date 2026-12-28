# Match many references at once

**Date:** 2026-12-28. Christian asked whether biblio-glutton could help to link references, and agreed to this plan instead. He accepted its recommendations on the same day, and added the national libraries and the order of the databases. This is a shorter version of the approved [spec](https://claude.ai/artifact/G2hHe96nSFzdKiq4QS1241). What was decided while building it is at the end.

## Recommendation

The page "Citing" gets the button "Find records". A job then looks up all references that were extracted from a PDF in OpenAlex, the library catalogues and Crossref. Certain matches complete the reference, uncertain ones are only suggested.

- **The current library does not change.** The job works on the entries in "Cited references". An item is created only when the user adds the reference, but then with correct data and a link to its record.
- **Author and title are searched separately.** In a trial, this decided whether OpenAlex found 14 of 24 references or none.
- **Three national libraries are added as catalogues:** the British Library, the Bibliothèque nationale de France (BnF) and the Library of Congress.
- **An administrator sets the order** in which the databases are asked.
- **Court decisions, statutes and short references are left out.** These databases do not have them, and a search returns something wrong.

biblio-glutton was rejected because it matches against a copy of Crossref, which does not have most books and older articles in law and the humanities.

## What users see

1. **Start.** "Find records" looks up the ticked references or, if none is ticked, all that have no record yet. The button is missing if no database is switched on, or if the user cannot edit.
2. **Go on working.** The job shows its progress and can be cancelled. What it has found until then stays.
3. **Look through the list.** A new column "Record" shows the result, and a filter shows only the suggestions.
4. **Decide.** The details of a row show the printed text above the suggested records, each with "This is it", and below them "None of these".
5. **Add.** "Add the selected" works as before. The new item has the data of the record and the relation `schema:sameAs` to it.

| Column "Record" | Meaning | What happens to the entry |
| --- | --- | --- |
| Name of the database | Certain match, or confirmed by a user | It takes over the data of the record. The printed text stays |
| Suggestion | One or more records could be right | Nothing until somebody decides |
| Not found | All databases were asked | Nothing |
| Not searched | Author or title is missing | Nothing |
| Empty | Not asked yet, for example because a daily limit was reached | Nothing. The next run goes on here |

An entry exists once, however many items cite it. Each match therefore counts for all PDFs that cite the publication.

## How references are matched

1. **By identifier,** if the reference has a DOI or ISBN. The title has to agree too, because extracted identifiers can be wrong.
2. **By author and title,** in one database after the other. Library catalogues are not asked for articles and chapters.
3. **Stop at the first certain match.** So the order also decides whose data is used.

The suggested order is OpenAlex, DNB, Library of Congress, K10plus, British Library, BnF, Crossref: fast databases with good data first. Administrators change it in the settings of `records`, in the list "Databases". One without a tick is not asked by the job. "Find records …" for a single item still asks all databases, and shows them in this order.

Bibliograph compares the fields itself and ignores the order in which a database returns its results, because reviews often come first.

| Comparison | Result |
| --- | --- |
| Same DOI or ISBN, and the title agrees | Certain |
| Book: same title, first author and year, and only one such record in the database | Certain |
| Article or chapter: the same, and also the same journal or book, or the same volume and first page. For articles in the same journal, the years may differ by one | Certain |
| Same title, author and year, but several records, or nothing else to compare | Suggestion |
| Same title and author, but another year | Suggestion, marked as "other edition" |
| Another author or another title | Not shown |

The journal has to agree because of reprints. Another edition is never certain, because page numbers in a footnote are right only for the edition that was cited.

## What the databases can do

A trial on 2026-12-28 used 24 well-known references: 13 books, 10 articles and one court decision, in German, English and French. The table counts records with the same title, first author and year.

| Database | One line of text | Author and title separately | Time for one search |
| --- | --- | --- | --- |
| OpenAlex | 0 of 24 | 14 of 24 | 0.1 to 0.5 seconds |
| Library of Congress, only books | Not tried | 13 of 13 | 0.2 to 0.9 seconds |
| British Library, only books | Not tried | 9 of 13 | 1 to 4 seconds |
| DNB, only books | 8 of 13 | 8 of 13 | 1 to 2 seconds |
| BnF, only books | Not tried | 6 of 13 | 3 to 20 seconds |
| Crossref | 6 of 24 | No gain in 8 trials | 4 to 25 seconds |

Together they found 18 of 24: all books and 5 of the 10 articles. Older articles in German are the gap that remains. Extracted references will give worse results. K10plus cannot be reached from the cloud and was not tried.

All three national libraries offer SRU without registration, and are switched off at first:

| Library | Address | Format | Search for author and title |
| --- | --- | --- | --- |
| Library of Congress | `https://lx2.loc.gov/sru/lcdb` | MARC 21 | `dc.creator`, `dc.title` |
| British Library | `https://eu06.alma.exlibrisgroup.com/view/sru/44BL_MAIN` | MARC 21 | `alma.creator`, `alma.title` |
| BnF | `https://catalogue.bnf.fr/api/SRU` | UNIMARC | `bib.author`, `bib.title` |

- **Library of Congress:** it finds nothing if a word has an umlaut or accent, so the search sends letters without them. It does not describe its search fields.
- **British Library:** no terms of use for this address were found. Somebody has to ask metadata@bl.uk before a release offers it.
- **BnF:** `sru-marc` has to learn UNIMARC, which also opens other catalogues such as SUDOC.

OpenAlex allows about 1,000 searches a day with a free key, and about 100 without. Crossref allows one search at a time and one per second, or three with an email address.

## Where the code goes

| Part | Change |
| --- | --- |
| Plugin API | `ItemSource` gets `find_work`, `pace` and `suggested_place`. A new interface `RecordFinder` connects `records` and `reference_extraction` |
| Settings | Lists get an option with which their entries can be ordered |
| `crossref`, `openalex`, `library_catalogs` | Each implements `find_work` with its own search fields. Catalogues get conditions for author and title |
| `library_catalogs`, `libraries/sru-marc` | Three more catalogues, and UNIMARC |
| `libraries/reference-matching` | The rules for "certain" and "suggestion" |
| `records` | The setting "Databases", and `RecordFinder`: order, pace, comparison |
| `reference_extraction` | Button, job, column, suggestions, and a table with what was asked and decided |

- **One queue for each database** serves the whole installation, so that two users together stay within its pace.
- **A database that fails or has reached its limit** is left out for the rest of the job, with a message. Its references stay open.
- **What was asked is remembered** for each entry and database. After 90 days, "Not found" is asked again.
- **The extracted data is kept** beside that of the record. "Undo the match" brings it back.
- **Entries that turn out to be the same publication** are joined.
- **What leaves the server:** DOI or ISBN, or author, title and year. Never the PDF or the printed text, and only after a click.

## Decided by Christian

| Question | Decision |
| --- | --- |
| May a certain match change the entry in "Cited references" without a click? | Yes |
| Does the decision of one user count for everybody who cites the same publication? | Yes, with "Undo the match" |
| Does the search start by itself after each extraction? | No. An administrator can switch it on |
| Which further databases? | British Library, BnF and Library of Congress |
| Who sets the order of the databases? | The administrator |

## Steps

| Step | State |
| --- | --- |
| 1. Search, rules and order: `find_work`, the rules, the setting "Databases". "Find records …" for single items improves at once | Built on 2026-12-28 |
| 2. National libraries: first the Library of Congress and the British Library, then UNIMARC and the BnF | Built on 2026-12-28 |
| 3. Measurement with about 100 references that GROBID has extracted. At least 98 percent of the certain matches have to be right, otherwise the rules become stricter | Done on 2026-12-28, with more references, see below. The rules stay as strict as they are |
| 4. Many references: the job, the column "Record", suggestions and decisions | Built on 2026-12-28 |
| 5. Many items of a library: the same job for the items selected in the table | Built on 2026-12-28 |

## Decisions while building

**Step 1**

- **Result with the 24 references of the trial:** "Find records …" now has a certain match in OpenAlex for 13 of them, and in the DNB for 5 of the 13 books. Title, author and year were right in all of them. Crossref was not tried again.
- **At most one record of a database is certain.** If two fit equally well, both are only suggested, because nobody but the user can tell printings and duplicates apart. If a database has more records than it has returned, only an identifier makes one certain.
- **An ISBN with another year** means another edition, because publishers use the same ISBN for several printings. The spec treated it like a DOI.
- **A DOI with another title** is no longer ticked in "Find records …", as the rules demand.
- **"Find records …" shows more than the job will.** Records with another title or author come last instead of being left out, and if the search by author and title finds nothing, the database is asked for one line of text. The user looks at each record, so something that fits less is better than nothing. Catalogues are asked for articles only in this way.
- **K10plus has no conditions for title and author yet.** Its server cannot be reached from the cloud, and no documentation of their names was found. It is asked for all words, as before. Somebody who can reach the server has to supply the names.
- **The setting "Databases" got its ticks only with step 4,** as did `ItemSource.pace`, because they have no effect without the job.
- **`WantedWork` also has the main title,** because OpenAlex and catalogues find more without the subtitle. A full stop ends the main title only after a word of more than four letters, so that "Dr." and "Art." do not.
- **"Undo" in lists of settings** could forget that an entry was switched off, if it was removed at once after that. This older mistake is corrected.

**Step 2**

- **Links to the Library of Congress** use its control number (LCCN), as in `https://lccn.loc.gov/61019040`. Records without one can be imported, but not linked.
- **Links to the British Library** use the page of its catalogue with the number of the title. The spec knew no address for it; Wikidata describes this one for its property [British Library catalogue ID](https://www.wikidata.org/wiki/Property:P14502). The pages of both libraries could not be opened from the cloud.
- **What only these catalogues need** is not a field in the dialog: `number` says that the address has the LCCN, and `letters` that words are sent without accents.
- **Result with the 13 books of the trial:** the Library of Congress has a certain match for 12 of them, and the British Library for 7. Three more are only suggested, because the library has the same edition twice: Dworkin in the Library of Congress, and Hart and Fuller in the British Library. The British Library has the other four only in other editions or translations, or not at all.
- **UNIMARC** is recognized by its fields and not by a setting, so that administrators can add other catalogues with it. Their look-up accepts UNIMARC too, and prefers MARC 21 if there is both.
- **The BnF** keeps an ISBN as it is printed: books from before 2007 are found only with 10 digits. So it is asked for both forms, with the placeholder `{other_isbn}`. It does not accept version 1.1 of SRU, so each search costs a second, short request.
- **Result of the BnF with the 13 books:** 9 certain matches, all of them right. Its older records have a comma between title and subtitle, which `reference-matching` now knows.

**Step 3**

- **What was measured:** 18 open-access articles in English, French, Italian and Spanish from law, history, philosophy and literature, most of them from the dataset [mixed-article](https://huggingface.co/datasets/sciencialab/mixed-article). GROBID with the flavor `article/footnotes-refs` found 1,771 different references in them. OpenAlex, the DNB (1,704) and the Library of Congress were asked for all of them, the slower databases for a random part: the British Library and the BnF for 316, Crossref for 242. More references than planned were needed, because only few have a certain match.
- **Certain matches are right:** 211 were compared by hand with the printed text, and 210 are the cited publication. The other one is a licensed edition of the same year from another publisher. This is more than the 98 percent that the spec demands. All were compared by the assistant, not by a librarian.
- **Few references have one:** 140 of the 1,771, although not all databases were asked for all. In every third reference of the random part, 50 of 106 were complete references to a publication. The others are archival documents, laws, decisions, short forms such as "Beiser, Enlightenment, 309", and sentences that GROBID took for references. Of the 50, 13 had a certain match, and for 17 a database had the same title, so they can become suggestions. For 20, nothing was found.
- **References without a name need no search.** 658 of the 1,771 have none, and none of them had a certain match. The job of step 4 should leave them out, unless they have an identifier. It also must not show records with another title, because databases find something for almost every sentence.
- **Names need care in step 4:** GROBID sometimes returns "See K Dupuy" as the family name, or "Fromont Cécile" the wrong way round. Then author and record do not agree, although the title does.
- **The order fits:** OpenAlex had the most certain matches, the Library of Congress added many books in all languages, and the DNB few, because none of the articles is in German. Crossref takes 7 seconds for a search, so it stays last. But it knows chapters better than OpenAlex, which has the publisher where the title of the book should be.
- **Crossref never had a certain match without an identifier.** It counts everything that shares a word with the question, so "more was found than returned" was always true. `find_work` now returns the number of records as `total`.
- **Names of journals** are compared without "The", with "&" as "and", and without a volume before the name, because GROBID reads "(2017) 105 Energy Policy" in this way.
- **Years of articles may differ by one** if title and journal are the same, the title is long and the volumes do not differ. OpenAlex has the year in which an article was online, and footnotes that of the issue.
- **Catalogues are asked for the first eight words.** The Library of Congress refuses addresses with more than about 500 characters, and also parentheses in a word.
- **The Library of Congress answers with errors for some seconds from time to time.** The job has to try such references again.

**Step 4**

- **"Find records" looks up all open references that are not in the library,** and not the ticked ones as planned. What the library has already is ticked by itself, so the ticks would usually select exactly the references that need no record. A single reference can be looked up in its details.
- **The button is below the list,** beside "Add the selected", because it is useful only if there are references.
- **References that need a user's decision about a similar item** are looked up too. A record can add the identifier that decides the question.
- **Suggestions have the same title and author,** or the same identifier. Everything else is left out, see step 3. At most five records of a database are stored.
- **If an identifier leads to nothing that fits,** title and author are used, because services misread identifiers in PDFs.
- **Only one request at a time goes to a database,** from the whole installation. A job looks up four references at the same time, so that a slow database does not hold up the others.
- **A database that does not answer** is asked once more after three seconds. After three references in a row without an answer, the job leaves it out. The result names each database that has not answered, and the references concerned stay open.
- **Answers are stored at once,** so nothing is lost if the user cancels or the server stops.
- **Entries become one** if a record has an identifier that another entry has. Everything that cites one of them then cites the other.
- **"Undo the match" also rejects the record,** so that the next search does not bring it back. Rejections stay when the databases are asked again.
- **"After each extraction"** is a setting of `reference_extraction`, and switched off at first, as decided.
- **Not included:** names that GROBID has read wrongly ("See K Dupuy") are not repaired. The search finds nothing for them, or only suggestions by identifier.

**Step 5**

- **Only links are added.** The spec did not say what a certain match changes in a library. These are items that people have edited, so a wrong match must not spread unnoticed. "Compare" takes over data, for one item at a time. Christian was asked, and the coordinator of the project chose this most careful option in the meantime. Empty fields could be filled later.
- **Suggestions are not stored** for items of a library. The job tells which items have some, and offers to select them. "Find records …" on the page "Relations" then asks the databases again, and shows more records than the job.
- **One search for both:** `RecordFinder.find_all()` asks the databases for items and for references from PDFs. A `RecordKeeper` decides what happens with the results.
- **At most 1,000 items at once,** because one database after the other can take several seconds for each item.
