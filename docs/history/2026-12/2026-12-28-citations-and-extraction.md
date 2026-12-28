# Citations, references from PDFs, files and text recognition

**Date:** 2026-12-28. Christian asked on 2026-12-27 for a plugin that extracts references with GROBID, and extended the plan on the next day by files in Bibliograph's own libraries and by text recognition. This is the approved spec. What was decided while building it is at the end.

## Recommendation

Four new plugins, and files for Bibliograph’s own libraries:

| Part | Task |
| --- | --- |
| `citation_links` | The pages “Citing” and “Cited by” |
| `reference_extraction` | Registration of services, the job, and the library for cited references |
| `grobid` | One service for each selected flavor of a GROBID instance |
| `ocr` | Text recognition for PDFs without a text layer, as a job |
| Files | Attachments in every library, stored in Zotero’s format on the server or on a WebDAV server |

Code for more than one plugin is in library packages. The [visual concept](https://claude.ai/artifact/68emfzN4L3ntvkoA2DmKaK) shows the pages and can be tried out.

- **No extracted reference is lost.** What is not in the current library is kept in a library of its own, “Cited references”, which is created at the first extraction.
- **Nothing changes in the current library until the user adds it.** The user ticks references on the page “Citing”, on the same day or a year later.
- **The page “Relations” stays readable.** “cites” is folded there and leads to the new pages.
- **A further service needs only server code.** Everything that other extractors can use is in shared functions.

Two questions are open, listed at the end.

## Flavors

A flavor replaces some of GROBID’s models by others for a certain kind of document. Three facts from the [source code](https://github.com/kermitt2/grobid) (`master`, read on 2026-12-27) shape the design:

| Fact | Consequence |
| --- | --- |
| No request returns the flavors of an instance | They are read from the selection field “Flavor” of its web page, which versions 0.8.2 and 0.9.0 have, and also the branch with `article/footnotes-refs` |
| `processReferences` has no parameter for a flavor | Flavors use `processFulltextDocument`, which also returns the references but does more work |
| An unknown flavor causes no error. GROBID silently uses the standard models | Only flavors that the instance names, or that an administrator has entered, become services |

The settings list the flavors of the instance with checkboxes. Each one with a tick is a service in the menu:

| Service in the menu | Flavor | Ticked at first |
| --- | --- | --- |
| GROBID: standard | none | Yes |
| GROBID: Article, Footnotes refs | `article/footnotes-refs` | Yes, if the instance has it. It is not in the official version |
| GROBID: Article light with refs | `article/light-ref` | No |
| GROBID: 3GPP | `sdo/3gpp` | No |
| GROBID: IETF | `sdo/ietf` | No |
| none | `article/light` | Not in the list, because it returns no references |

For law and the humanities the flavor matters most. In a [test with four articles](https://arxiv.org/abs/2606.01109), standard GROBID found 21 to 27 percent of the authors, journals and dates, and the flavor for footnotes 60 to 73 percent.

The list is read when the address is saved, when the plugin starts, with “Read again”, and at most once an hour. A flavor that is new after an update appears without a tick. If the instance does not answer, the last list stays.

As a safeguard, Bibliograph checks each answer: since version 0.8.2, the TEI header names the flavor that was used, and `flavor=null` if GROBID did not know it. The user then sees that the standard models have read the document.

## What users see

1. **Choose a service.** The page “Citing” has the button “Extract references”, whose menu has one entry for each registered service. Without any service, or without the right to edit, there is no button.
2. **Go on working.** The job shows its progress on the page and beside the number of items, and can be cancelled there.
3. **Look through the list.** When the job has ended, the page lists all references, with the printed text of the selected one.
4. **Add.** “Add the selected” creates the new items in the open folder, and the relations “cites”. The other references stay in the list.

| State in the list | Meaning | Ticked at first | “Add the selected” |
| --- | --- | --- | --- |
| Linked | The item has the relation “cites” already | No checkbox | Nothing |
| In the library | Same DOI, PMID or ISBN, or recognized before | Yes | Adds only the relation |
| Perhaps in the library | Same title, year and first author | No | Asks first: “It is the same” or “Not the same” |
| Not in the library | Nothing found | No | Creates the item and the relation |

### The pages “Citing”, “Cited by” and “Relations”

| Page | Content |
| --- | --- |
| Citing | What the item cites: its relations “cites” and the kept references. With filters for the states, a search, and the buttons “Extract references” and “Find citations …” |
| Cited by | What cites the item, in all libraries that the user can open. Also items whose extracted references were recognized as this item |
| Relations | All relations as before. Every group can be folded, and “cites” is folded at first, with its number and a link to “Citing” or “Cited by” |

Both lists are loaded in parts while scrolling. The page “Relations” loads the citations only when the group is opened. Today it loads everything at once.

The pages belong to the plugin `citation_links`, because they also serve `citation_data` and citations that somebody enters by hand. The name `citations` is taken by the plugin that formats bibliographies. More exact relations of CiTO, such as “cites as evidence”, appear on the pages too.

Each new relation has the detail “source”, which leads to the attachment that was read. For a PDF from the computer there is none.

## The library “Cited references”

There is one for the whole installation. It is a normal library of Bibliograph, so search, export and backup work without new code.

- **Created when needed:** the first extraction creates it. An administrator can switch this off in the settings of `reference_extraction`. Then only references that are in the current library are listed, with the number of the others.
- **Only administrators can open it.** The core gets a mark for such libraries: administrators see them in the group “Administration”, and they cannot be added to a project. This rule belongs into `Access.libraries()`, through which every check goes.
- **Users see single entries,** and only through an item that they can open and that cites them. They do not learn who else cites an entry.
- **Each publication is there once.** Entries with the same identifier are merged, and without one, those with the same title, year and first author. The printed text stays with each citation, so a wrong merge can be recognized.
- **Who cites what** is in a table of the plugin in the file of this library: citing item, entry, service, footnotes, printed text, date, and the item that an entry has become in a library.

Citations of kept references are not relations of the citing item. A Zotero library stores relations in a note, which would grow by hundreds of lines and be synchronized to everybody. In the graph, users would get many relations to items that they cannot open.

## Registration of extraction services

A plugin provides `ReferenceExtractors`, in the same way as `CitationSources` for citation data. The interface is part of the plugin API, in a new file `extraction_api.py`:

```python
class ExtractedReference(BaseModel):
    item: ItemChange  # with the general names of Zotero's fields, as in ItemSource
    text: str = ""  # as printed, so that the user can compare
    place: str = ""  # where it is cited, for example the number of the footnote


class ExtractedReferences(BaseModel):
    references: list[ExtractedReference]  # in the order of the document
    problems: list[str] = []  # messages for the user


class Extraction(ABC):
    """One run, for one user and one library."""

    @abstractmethod
    def run(self, pdf: Path, progress: Callable[[int, int], None]) -> ExtractedReferences:
        """Blocks, often for minutes. `progress` raises an error if the user has cancelled."""


class ReferenceExtractor(ABC):
    id: str  # unique, starts with the ID of the plugin
    label: str  # in the menu
    description: dict[str, str] = {}  # by language, shown as a tooltip

    def is_offered(self, library: str) -> bool:
        return True

    @abstractmethod
    def prepare(self, user: User, library: str) -> Extraction:
        """Called in the route, before the job starts. Can ask for a missing key or refuse."""


class ReferenceExtractors(ABC):
    @abstractmethod
    def extractors(self) -> Sequence[ReferenceExtractor]:
        """Called for each request, because settings can change. Returns at once."""
```

`prepare` is separate from `run` because the client can ask for a missing key only while the request is open. Language models need this, GROBID does not.

### What the plugin `reference_extraction` does

It requires `citation_links`, and adds its button there.

1. **Start:** the route takes the item, the attachment and the service, checks the right to edit and whether the PDF has a text layer, calls `prepare` and starts the job. The PDF is not a parameter of the job, because the job queue would store it.
2. **Job:** it runs the service, compares the references with the current library and with “Cited references”, and stores them there in one step at the end. A cancelled job stores nothing.
3. **List:** the page “Citing” asks for a part of the list, with filter and search. The states are determined for each request, so an item that was added in another way is recognized too.
4. **Add:** one request saves the new items first, then all relations of the citing item in one change. If somebody else was faster, it tries again, as `citation_data` does.

### Shared functions

| Function | Package | Today |
| --- | --- | --- |
| Convert TEI (`biblStruct`) into reference data | `libraries/tei-references` | New |
| Recognize a publication by identifier, or by title, year and first author | `libraries/reference-matching` | Identifiers in `citation_data`, the rest is new |
| Store files in Zotero’s format: local, WebDAV, S3 | `libraries/zotero-storage` | In `zotero-replica` |
| Recognize text, and check the text layer of a PDF | `ocr-kit` in `pte-plugins`, shared with PDF-TEI-Editor | In PDF-TEI-Editor, a simpler check in `text_import` |

The packages know nothing about Bibliograph. Three things stay outside of them, because they work with its own types: `adapt` is in the plugin API since [PR 406](https://github.com/cboulanger/bibliograph/pull/406), `context.web` gets `post_file`, which sends a file and waits for a long answer, and adding “cites” relations is an action of `citation_links`.

A service therefore only sends the PDF and returns references.

## The plugin `grobid`

It requires `reference_extraction` and has no client code. The form for its settings appears in the menu “Admin”, “Plugins” by itself.

### Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| Address | empty | For example `http://localhost:8070`. Without it, no service is offered |
| Flavors | see above | Checkboxes for the flavors on the web page of the instance. “Add …” is for an instance whose page does not show them |
| Complete references | No | Lets GROBID look up each reference in Crossref or biblio-glutton (`consolidateCitations`): no, only add the DOI, or replace all details |
| Time limit | 300 seconds | For one PDF |
| Key | none | Optional, for an instance behind a login. It is sent as `Authorization: Bearer` and is kept in the secret store |

Lists with checkboxes exist in the settings since the library catalogues, but their entries are fixed in the code of the plugin. They get a function that supplies the entries while the application runs.

“Connect” asks for `/api/version` and the flavors, and fills the list. It also reminds the administrator that PDFs are sent to this address.

### Requests

| Service | Request | Parameters |
| --- | --- | --- |
| Without a flavor | `POST /api/processReferences` | `input`, `consolidateCitations`, `includeRawCitations=1` |
| With a flavor | `POST /api/processFulltextDocument` | The same, with `flavor` and `consolidateHeader=0`, because GROBID otherwise looks up the article itself in Crossref |

`context.web` cannot send files yet, stops after 20 seconds and waits at most 5 seconds for a busy service. It gets a method `post_file` with a time limit of its own.

| Answer of GROBID | What happens |
| --- | --- |
| 200 | The references are converted |
| 204 | “No references were found” |
| 503, all engines are busy | The job waits and asks again after 5 to 10 seconds, as GROBID recommends, until the time limit is reached |
| 500 with `NO_BLOCKS` | “This PDF has no text layer”, with the way to text recognition |
| 500 with another code | A message with the code, such as `TOO_MANY_TOKENS` |

### Conversion

Both requests return TEI, which the package `tei-references` converts. Only `biblStruct` elements in the list of references count, not the description of the article itself. BibTeX would be simpler, but GROBID offers it only without a flavor.

| In the TEI | Item |
| --- | --- |
| `analytic` and a title of the level `j` | Journal article |
| `analytic`, a title of the level `m`, and `meeting` | Conference paper |
| `analytic` and a title of the level `m` | Book section |
| Only `monogr` | Book |
| No title | Document, with the printed text as its title |
| `idno`, `ptr` | DOI and address. PMID and arXiv number go into the field “Extra” |
| `biblScope`, `imprint` | Volume, issue, pages, date, publisher, place |
| `note` of the type `raw_reference` | The printed text in the window |
| `n` (flavor for footnotes) | The number of the footnote in the window |

GROBID does not say what kind of publication a reference is, so the type is a guess from its structure. Reports, theses and court decisions often become books or documents.

## Files in Bibliograph’s own libraries

Libraries of Bibliograph itself get attachments with files. The plugin `references` stores them with the same code as the plugin `zotero`: the storages move from `zotero-replica` to the package `zotero-storage`, which both use. The page “Attachments”, the viewers and the text editor work without changes, because they use only the interface `Files`.

An administrator chooses the storage for each library, with the same fields as for Zotero libraries:

| Storage | Format |
| --- | --- |
| Local (default) | `<key>/<file name>` in a directory of the library, as in Zotero’s directory `storage` |
| WebDAV | `<key>.zip` and `<key>.prop` with checksum and time, as the Zotero app writes them |
| S3 | As for Zotero libraries, without a counterpart in the Zotero app |

The files with `.zotero` in their names exist only in the local directory. The Zotero app never sends them to WebDAV:

| File | Content | In Bibliograph |
| --- | --- | --- |
| `.zotero-ft-cache` | The text of the document | Written and read. It is deleted when the file changes. For WebDAV and S3 it is kept on the server of Bibliograph |
| `.zotero-ft-unprocessed` | Text from Zotero’s server that the app has not indexed yet | Left alone |
| `.zotero-reader-state`, `.zotero-pdf-state` | Where the owner of the app was reading | Left alone, because many people use a library here |

- **Compatible means the same format, not a shared directory.** The Zotero app shows only files whose items are in its own database.
- **A native library never uses the WebDAV directory of a Zotero app.** The app regularly deletes files there whose keys it does not know. The directory is therefore named after the library.
- **For each attachment**, name, media type, checksum and time are stored, as in Zotero.
- **Deleting:** the trash keeps the files. After the final deletion they stay as long as a snapshot of the library knows them, so that going back works. The snapshots do not contain files, so administrators have to copy the directory too.
- **Copying** items between libraries takes their files along if the target can store files.

## Text recognition

The services need a text layer. If a PDF has none, the extraction does not start, and the user sees: “This PDF has no text layer. Recognize the text first.” If the plugin `ocr` is on, the message has the button “Recognize text …”. If the text layer is damaged, the message warns but lets the user go on.

### What can be reused from PDF-TEI-Editor

The plugin `ocrmypdf` cannot be used as it is, but nearly all of its work can:

| Part | Reusable |
| --- | --- |
| Engine for OCRmyPDF and Tesseract, replacing damaged text layers, repairing footnote markers, better language models | Yes. It uses the editor only for messages, settings, progress and language codes |
| Base class of engines, registry, check of the text layer | Yes, with the same few changes |
| Job, storage of the result, dialog | No. They depend on the files, rights and interface of the editor |
| Correction with language models | Later. Part of it depends on the editor’s TEI |

This is the way that the language models went. `pte-plugins` gets the package `ocr-kit` with base class, registry, checks and progress, and the package `ocrmypdf` with the engine. PDF-TEI-Editor switches to both, so that nothing exists twice. The repair of footnote markers matters here in particular, because the flavor for footnotes needs them.

### The plugin `ocr`

1. **Start:** the page “Attachments” has the button “Recognize text …” for a PDF, for users who can edit. The dialog shows the languages and the options of the engine. The language of the item is selected at first.
2. **Job:** it shows the page that it is reading, and can be cancelled. Only one runs at a time, because recognition uses all processors.
3. **Result:** the PDF with the text layer replaces the old file through `replace_file`. If somebody has changed the file in the meantime, the result becomes a further attachment. In Zotero libraries the change is synchronized.
4. **Afterwards:** if the user came from “Extract references”, the message at the end offers to go on with the extraction.

The server needs the programs `tesseract` with its languages, and `ghostscript` for damaged text layers. Without `tesseract`, the plugin manager says what is missing. In Zotero libraries without a copy, the file is sent back to Zotero at once.

## Limits and special cases

- **No PDF at the item:** the menu has “Use a PDF from this computer …”. The file becomes an attachment of the item. If the library cannot store files, it is only sent to the service.
- **Several PDFs at one item:** Bibliograph asks which one to use.
- **Libraries without relations:** the pages “Relations”, “Citing” and “Cited by” are missing there.
- **Large files:** at most 50 MB, as in `text_import`.
- **Repeated runs:** another flavor adds what is new. References that are known already are not listed twice, but their footnotes are completed.
- **Wrong references:** the user can remove single ones from the list. The entry in “Cited references” is deleted if nothing else cites it.
- **A deleted item or library:** its citations are deleted, and the entries stay for the administrator.
- **What leaves the server:** the whole PDF, only to the address that an administrator has entered. With “Complete references”, GROBID itself sends the references on. Text recognition runs on the server of Bibliograph.

Not included: several GROBID instances, many items at once, marking the references in the PDF, training data for GROBID, kept references in the graph, and keeping the publications that “Find citations …” finds outside the library.

## Steps

1. **Pages:** the plugin `citation_links` with “Citing” and “Cited by”, and folded groups on “Relations”. `citation_data` moves its button there.
2. **Files:** the package `zotero-storage`, and attachments in Bibliograph’s own libraries.
3. **Registration:** interface, packages, `reference_extraction` with job, list and “Cited references”, tested with a service that exists only for tests.
4. **GROBID:** the package `tei-references` and the plugin `grobid` with settings and flavors, tested with recorded answers.
5. **Text recognition:** `ocr-kit` and `ocrmypdf` in `pte-plugins`, the switch of PDF-TEI-Editor, then the plugin `ocr`. Christian merges the pull requests in the `mpilhlt` repositories.
6. **Language models:** `text_import` registers its reader as a service. It is offered only where an administrator allows language models.

Each step is a pull request with tests for local libraries and those of other systems. So far, everything about GROBID here comes from its documentation and source code. Step 4 therefore includes a trial with a real instance, for example the [Space with the flavor for footnotes](https://huggingface.co/spaces/sciencialab/grobid-footnotes-refs), which was asleep on 2026-12-27 and which cloud sessions cannot reach yet.

## Open questions

| Question | Recommendation |
| --- | --- |
| May pages be straightened or turned? | Not at first. This moves the places of annotations that somebody has made in Zotero |
| Are files of finally deleted items kept as long as a snapshot knows them? | Yes. Otherwise, going back to a snapshot would show attachments without files |

### Decided by Christian

- **2026-12-27:** shared functions for everything that other extractors can use, flavors as checkboxes from the web page, the library for cited references, and the new pages with “cites” folded. Also a comparison of titles as a suggestion, a PDF from the computer, no permission for each library, and language models as a further service.
- **2026-12-28:** citations of kept references are no relations until the user adds them. The button is on “Citing”. There is one library “Cited references”. Unchecked references from language models are kept too. Code for more than one plugin goes into library packages. Bibliograph’s own libraries store files in Zotero’s format. Text recognition is a plugin with a job. The recognized PDF replaces the old file, and the dialog has the checkbox “Keep the old file as a further attachment”.

## State

| Step | State |
| --- | --- |
| 1. Pages | Built, 2026-12-28 |
| 2. Files | Built, 2026-12-28 |
| 3. Registration and “Cited references” | Built, 2026-12-28 |
| 4. GROBID | Built, 2026-12-28 |
| 5. Text recognition | Built, 2026-12-28. The pull requests [146 in pte-plugins](https://github.com/mpilhlt/pte-plugins/pull/146) and [1310 in PDF-TEI-Editor](https://github.com/mpilhlt/pdf-tei-editor/pull/1310) are merged |
| 6. Language models | Built, 2026-12-28 |

## Decided while building

### Step 1: pages

- **What is a citation** is decided by `is_citation` in the plugin API: all predicates of CiTO that lead from the citing to the cited publication, without a subject of their own. It was in `citation_data`, together with `cites` and `add_citation`. They work on types of the plugin API, so they are there and not in a library package.
- **`LinkedItems`** in the plugin API finds the items at the other end of statements, also in other libraries, with the rights of the user. It was in `relations`.
- **One line for each publication.** If an item cites another one in two ways, the column "Kind" names both. The numbers count publications, not relations.
- **Only the predicate `cites` is folded** on "Relations". More exact relations such as "critiques" are few and say more, so they stay visible there, and are on the new pages too.
- **Every group can be folded.** What the user has opened or closed stays for the next items until the application is loaded again. "Linked from" has groups too, so the kind of relation is no longer repeated in each line.
- **The server counts folded relations** and does not describe them. It still reads the citing items, because it can count only what the user may see.
- **The numbers in the names of the pages** are loaded a moment after an item is selected, so that going through the table with the arrow keys causes no requests. "Relations" has no number yet, unlike in the visual concept.
- **States, checkboxes and filters** of the visual concept come with step 3, because without kept references every line would have the same state.
- **Object IDs** are `citation_links-citing` and `citation_links-cited_by`, because contributions have to begin with the ID of their plugin.
- `LinkCell` moved from `graph` to `references`, because two plugins use it now.

### Step 2: files

- **What is known about a file is in a table,** `references_files`, and not in the fields `contentType`, `md5` and `mtime`. Users could change fields, and the editor would show them. Only `filename` is a field, as in Zotero libraries. It cannot be changed.
- **The settings for a storage are in the plugin API** (`storage_fields`, `StorageSettings`), because they work on types of the plugin API. The storages themselves are in `zotero-storage`.
- **The directory of a library** has its ID and a random part as its name, so that another library with the same ID later never sees the files. On a WebDAV server, `bibliograph-` stands before it. It can therefore never be `zotero`, and nothing has to be refused.
- **Another storage is accepted only if the files are there.** Otherwise a wrong setting would make all files of a library disappear. Moving files from one kind of storage to another is not included yet.
- **Deleting:** the plugin `backup` announces `SnapshotsChanged` after regular snapshots and when one is deleted. Then `references` compares the storage with the library and all snapshots, and deletes what none of them knows. It compares the whole storage, because a list of deleted files would itself go back in time with a snapshot. Without the plugin `backup`, nothing is deleted.
- **A replaced file is not kept for snapshots.** After going back, the attachment has the later file.
- **`.zotero-ft-cache`** is deleted when the file changes. Nothing writes or reads it yet, because nothing needs the text before steps 3 and 5.
- **Copying items to another library** takes the files along. `add_file()` accepts a key for this, so that the job can be repeated. An attachment without an item above it is copied without its file.

### Step 3: extraction services and "Cited references"

- **A library only for administrators** is a property of the library (`admin_only`), not a project without members, because an administrator could add members to a project by mistake. Administrators find it in the group "Administration", which is not stored.
- **Who cites what is in the file of "Cited references",** in tables of the plugin, so that a snapshot contains both the entries and the citations. The file of the citing library knows nothing about them.
- **The state of a reference is not stored.** It is compared with the library for each request, because users add and delete items all the time. For this, an index of identifiers and titles is in memory for each library that was needed. It follows the changes of the library.
- **What users decide** ("It is the same", "Not the same") counts for the entry and the library, so it also holds for other items that cite the same publication.
- **A similar item is never linked without a decision.** Such rows have no checkbox. References whose publication is in the library for certain are ticked at first.
- **Similar entries of "Cited references" are merged without a question,** because nobody could answer it at this moment. The printed texts of both stay.
- **The citing item itself is left out,** because some services find it at the beginning of the PDF.
- **A PDF from the computer is attached to the item** if the library stores files. The relation then has the attachment as its source. The content is not part of the job, because the job queue would store it.
- **Whether there is a text layer** is checked before the job starts: a page has 100 letters on average. Only services that need text ask for it.
- **The result is stored in one step at the end.** A cancelled job leaves nothing behind.
- **`citation_links` shows the references,** and `reference_extraction` adds what the user can do with them. The list therefore also works with other plugins that provide `KeptReferences`.
- **Compared with the visual concept,** the "Select all" checkbox is new, the library and the kind of relation are not shown in lists with references, and the column is called "Place" and not "Footnote", because services can also report pages.
- **`reference-matching`** is a library package, because the import from files could use it to find duplicates.

### Step 4: GROBID

- **Tried with a real server** on 2026-12-28, https://sciencialab-grobid-footnotes-refs.hf.space (0.9.2-SNAPSHOT), and an open-access article in law with 48 footnotes and a bibliography. `article/footnotes-refs` found 79 references, which are 66 publications, and the standard models 31, which are 28. The names of the flavors, the message for an unknown flavor and the refusal of a scanned PDF were right too. The answers in the automatic tests follow the source code of GROBID.
- **What GROBID gets wrong there:** the references of the bibliography have the number of the last footnote, 48. Words such as "See" become part of a name, and the same court decision appears once for each paragraph that is cited. Nothing corrects this in Bibliograph: the user chooses what to add.
- **The names of flavors come from the web page,** as the instance shows them. `article/light` and `blank` are left out, because they return no references. `article/footnotes-refs` has a tick at first, all others none.
- **The list is read** when the address changes, when the plugin starts, with "Save and check", and at most once an hour when somebody asks for the services. There is no separate button "Read again".
- **Entries of a list that are known only while the application runs** are a new function of the settings, `EntryFunctions.known`. If an administrator has added a flavor that the server names later, the entry of the administrator stays.
- **References that name no publication,** such as "Ibid., p. 5", are left out, and the result says how many. With the flavor for footnotes, there can be many. A short reference with a name, such as "Weber (note 3)", is kept, with the printed text as its title, because GROBID does not connect it with the full reference.
- **"Cancel" ends the job at once,** but GROBID goes on until it has finished the PDF, because it has no request to stop it.
- **`send_file`** in the plugin API returns the status and the content also for errors, because their meaning depends on the service. It calls a function about twice in a second, so that a job can be cancelled while it waits.
- **`ExtractorsChanged`** tells the clients that the menu has to be loaded again.

### Step 5: text recognition

- **One package instead of two.** `ocr-kit` in `pte-plugins` contains the engine for OCRmyPDF as an extra, `ocr-kit[ocrmypdf]`. A plugin that only checks the text of PDFs, such as `reference_extraction`, does not need the programs. The registry of engines and the download of better language models stay in PDF-TEI-Editor, because nothing else uses them.
- **The dialog shows only the languages and two checkboxes,** not the options of the engine. The engine chooses the method from the state of the text. Straightening and turning pages is not offered, see the open questions.
- **A PDF with a good text stays as it is,** unless the user wants to replace the text. Scans with only a printed note on each page, for example about the archive they come from, count as scans.
- **The job copies the file when it begins,** and not when the user starts it, so no copy has to wait on the server. Rights are checked again before the result is stored.
- **The next job waits for the engine.** A cancelled job ends at once, but the engine stops only at its next step.
- **The old file is stored before the new one takes its place,** so that it cannot get lost.
- **`recognizeText` is an optional action of `references`.** So `reference_extraction` does not know the plugin `ocr`, and another plugin could do the same. The dialog of `ocr` shows the reason, instead of a message with a button before it.
- **A PDF from the computer without text is attached to the item too,** because its text could not be recognized otherwise.
- **A damaged text** is only a remark in the result, because reading the whole file would make the user wait at the beginning.
- **Without `tesseract` the plugin does not start,** and the plugin manager says what is missing.

### Step 6: language models

- **`text_import` provides the service itself,** without requiring `reference_extraction`. If that plugin is off, nobody asks for the service.
- **The service needs text,** although some models can read scans. With text, invented identifiers are recognized, long documents can be divided, and the place can be shown. Scans go through text recognition first.
- **The place is the page of the PDF,** and the printed text is what stands around the title there. The program looks it up, not the model, so a title that the model has invented or changed has neither.
- **The whole text is read,** at most 200,000 letters, because citations in footnotes are everywhere. For longer documents, the message points to the import from selected pages.
- **There is one service for all models,** the one that the user has chosen in the settings.
- **The menu follows the settings.** The plugin API has the event `ModelsChanged`, so that "Language model" appears and disappears at once when an administrator allows or forbids language models for a library.
