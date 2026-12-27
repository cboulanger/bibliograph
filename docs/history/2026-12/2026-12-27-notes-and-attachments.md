# Viewers for notes and attachments

Notes and attachments were a column on the page "About", notes without their formatting, and files only as links. Christian asked for a page for each with a list, a viewer beside it that can move to a browser window, and viewers and editors as plugins: PDF.js, notes as in Zotero, and an editor for Markdown.

## What was built

- **Pages "Notes" and "Attachments"** in the editor of `references`, with a list, and their number on the button.
- **Extension point `viewers`** of `references`, see [Notes and attachments](../../development/plugin-development.md#notes-and-attachments).
- **Plugin `note_viewer`:** notes as HTML that can only be read.
- **Plugin `pdf_viewer`:** one page at a time, with paging, zoom and panning.
- **Plugin `markdown_editor`,** and the qooxdoo library [qxl.md-editor](../../../client/libraries/qxl.md-editor/README.md) that it uses.

## Decisions

- **A library of our own for Markdown.** The list of qooxdoo packages has no editor for Markdown, only `qx-showdown`, a converter. The library is a directory in this repository until it gets one of its own.
- **Notes stay HTML,** as in Zotero. The Markdown editor converts a note when it is opened and saved.
- **Markdown only if nothing is lost.** The plugin converts a note to Markdown and back and compares both. If something is missing, such as a table, a color or a citation, the button is disabled and tells why.
- **Notes are cleaned with a list of allowed elements, and shown in a frame without scripts.** They can come from other users and systems. Pictures from other sites are not loaded.
- **The look of Zotero was written anew.** Its style sheets have the AGPL, which does not fit the MIT license of this repository. Only measures such as sizes and distances are the same. Colors come from our theme, so that the dark version works.
- **"Open in a new window" moves the document.** The page then shows nothing, so that a note is not edited in two places. The window stays open when another item is selected, and closes when its note or attachment is deleted.
- **PDF.js is stored in the repository** (4.8 MB with fonts and character maps), because the client has no build scripts of its own. Its README tells how to update it.
- **PDF pages are drawn in the main window and copied,** because PDF.js uses the document in which it was loaded. In other windows it draws as for printing, which does not wait for the main window to be visible.

## Not included

- A WYSIWYG editor. It can be added as one more viewer with `isEditor`, without changes to `references`.
- Selecting and searching text in PDF files, annotations, and files with a password.
- Colors for the syntax in the Markdown editor.
- Files in Bibliograph's own libraries. They still store none, so there the page "Attachments" only has links.
