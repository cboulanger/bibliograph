# qxl.md-editor

A small editor for Markdown for [qooxdoo](https://qooxdoo.org): a text field with buttons, keys and a preview, and functions that turn Markdown into HTML and back. It works without a server and loads nothing from other sites.

## Setup

Add the directory to `libraries` in `compile.json`. The scripts it needs are in the library, and the compiler adds them to the application.

## Usage

```javascript
const editor = new qxl.mdeditor.Editor();
editor.setValue("Some **bold** text");
editor.addListener("changeValue", () => console.log(editor.getValue(), editor.getHtml()));
```

It can be used in forms like a text field. `changeValue` is fired when the user leaves the text. The property `preview` switches to the preview.

The constructor accepts icons for the buttons: `new qxl.mdeditor.Editor({ bold: "@BootstrapIcons/type-bold/16" })`. Buttons without an icon show a short text. The IDs are `bold`, `italic`, `strike`, `heading`, `bullets`, `numbers`, `quote`, `code`, `link` and `preview`.

| Class | Content |
| --- | --- |
| `qxl.mdeditor.Editor` | The widget |
| `qxl.mdeditor.Html` | `fromMarkdown()`, `toMarkdown()`, and `isLossless()`, which tells whether Markdown can express everything in an HTML text |
| `qxl.mdeditor.Page` | A widget that shows a page such as a README: scrolls to headings with the attribute `data-anchor`, tells which section is visible, highlights words, and passes on clicks on links |
| `qxl.mdeditor.Text` | What the buttons do with the text, without a widget |

## Supported Markdown

Paragraphs, line breaks, headings, bold, italic, struck out, links, images, lists, quotations, code and lines. A single line break stays one. HTML in Markdown is shown as text, so the result contains no scripts. There are no tables, and the text has no colors for its syntax.

## Included software

[markdown-it](https://github.com/markdown-it/markdown-it) 15.2.2 and [turndown](https://github.com/mixmark-io/turndown) 7.2.5, both with the MIT license. To update them, replace the files in `source/resource/qxl/mdeditor`.
