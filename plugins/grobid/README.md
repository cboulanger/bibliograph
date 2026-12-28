# GROBID

Finds the references in PDFs with [GROBID](https://grobid.readthedocs.io), a program that recognizes the structure of scholarly articles. It adds services to the menu "Extract references" of the plugin [References from PDFs](../reference_extraction/README.md).

## For administrators

You need a GROBID server that Bibliograph can reach. [The documentation of GROBID](https://grobid.readthedocs.io/en/latest/Grobid-docker/) explains how to start one with Docker. Then open "Admin", "Plugins", and select GROBID.

1. Enter the address, for example `http://localhost:8070`.
2. Press "Save and check". It tells the version of the server, and reads its flavors.
3. Put a tick to the flavors that users shall have. Each one becomes a service in the menu.

| Setting | Meaning |
| --- | --- |
| Flavors | Models for certain kinds of documents. "Standard" is for articles with a bibliography at the end. `article/footnotes-refs` is for articles with references in footnotes, as in law and the humanities. The official version of GROBID does not have it yet. |
| Complete references | GROBID looks up each reference in Crossref or biblio-glutton. This finds DOIs, but takes longer. |
| Time limit | How long to wait for one PDF. |
| Key | Only for a server behind a login. It is sent as `Authorization: Bearer`. |

If the server does not show its flavors on its web page, add them by hand.

## Good to know

- The whole PDF is sent to your GROBID server, and nowhere else. If references are completed, GROBID sends them to Crossref or biblio-glutton.
- GROBID needs text. For scanned pages, recognize the text first, see [Text recognition](../ocr/README.md).
- GROBID makes mistakes, more often with footnotes and older texts. Compare the list with your PDF.
- It does not say what kind of publication a reference is. Bibliograph guesses it, so theses, reports and court decisions often become books or documents.
- The number of the footnote comes from GROBID. The entries of a bibliography after the footnotes can have the number of the last footnote.
- Short references such as "Ibid., p. 5" are left out. "Weber (note 3)" stays, with this text as the title.
