/* global qxl */
/** Notes as Markdown and back, see {@link qxl.mdeditor.Html} */
@qx.decorator.Class()
class Conversion extends qx.dev.unit.TestCase {
  /** What Markdown can express comes back */
  "test notes that can be edited"() {
    const { Html } = qxl.mdeditor;
    const notes = {
      "": "",
      "<p>First &lt;line&gt;</p><p>Second &amp;amp; third</p>": "First <line>\n\nSecond \\&amp; third",
      "<div data-schema-version='9'><h1>Title</h1>\n<p>One<br>two <em>three</em> <b>four</b></p>\n</div>": "# Title\n\nOne\ntwo *three* **four**",
      "<ul>\n<li>\none\n</li>\n<li><p>two</p><ol><li>three</li></ol></li>\n</ul>": null,
      "<ol start='3'><li>three</li><li>four</li></ol>": null,
      "<blockquote><p>Quoted</p><p>twice</p></blockquote><hr><p>~~ a_b_c * d # e https://example.org/a_b_c</p>": null,
      "<pre>a  b\n```\n  c</pre><p><code>x*y*z</code> and <s>struck</s></p>": null,
      "<p><a href='https://example.org/?a=1&amp;b=2' rel='noopener noreferrer nofollow'>Link</a></p>": "[Link](https://example.org/?a=1&b=2)",
      "<p>1. No list</p><p>- neither</p><p># nor a heading</p>": null
    };
    for (const [note, text] of Object.entries(notes)) {
      this.assertTrue(Html.isLossless(note), `${note} became ${Html.toMarkdown(note)}`);
      if (text !== null) {
        this.assertEquals(text, Html.toMarkdown(note));
      }
    }
  }

  /** Notes that would lose something */
  "test notes that cannot be edited"() {
    const notes = [
      "<table><tr><td>Cell</td></tr></table>",
      "<p><span style='color: red'>Red</span></p>",
      "<p><u>Underlined</u></p>",
      "<p>H<sub>2</sub>O</p>",
      "<p><span class='citation' data-citation='%7B%7D'>(Smith, 2020)</span></p>",
      "<img data-attachment-key='ABCD2345' width='100'>",
      "<p style='text-align: center'>In the middle</p>"
    ];
    notes.forEach(note => this.assertFalse(qxl.mdeditor.Html.isLossless(note), note));
  }

  /** Otherwise, users could not edit again what they have written */
  "test what users write can be edited again"() {
    const { Html } = qxl.mdeditor;
    const texts = [
      "a\nb\n\nc",
      "- a\n- b\n\n  c\n    - d\n\n1) e\n2) f",
      "| a | b |\n| --- | --- |\n| 1 | 2 |",
      "<b>no HTML</b> & &copy; &amp;copy; <script>alert(1)</script>",
      "Title\n=====\n\n***both*** ~~gone~~ `a` ``b`c``\n\n```js\nx < 1\n```\n\n    code",
      "> quote\n> - list\n\n![picture](https://example.org/a.png \"title\")",
      "[bad](javascript:alert(1)) <https://example.org> https://example.org",
      "* * *\n\\* no list\n1986\\. No list",
      "- [ ] open\n- [x] done"
    ];
    texts.forEach(text => {
      const html = Html.fromMarkdown(text);
      this.assertTrue(Html.isLossless(html), `${html} became ${Html.toMarkdown(html)}`);
      this.assertFalse(/<script|<b>|href="javascript/.test(html), html);
    });
  }

  /** The element that Zotero puts around notes stays */
  "test the schema of Zotero"() {
    const { NoteEditor } = bibliograph.plugins.markdown_editor;
    this.assertEquals(`<div data-schema-version="9"><p>b</p></div>`, NoteEditor.toNote("b", `<div data-schema-version="9"><p>a</p></div>`));
    this.assertEquals("<p>b</p>", NoteEditor.toNote("b", ""));
  }
}
