/** Unit tests of {@link bibliograph.plugins.references.NoteText} */
@qx.decorator.Class({ name: "bibliograph.plugins.references.test.NoteText" })
class NoteTextTest extends qx.dev.unit.TestCase {
  /** Text comes back as it was */
  "test text becomes paragraphs and text again"() {
    const { NoteText } = bibliograph.plugins.references;
    const text = "First & <b>second</b>\n&lt; third";
    this.assertEquals("<p>First &amp; &lt;b&gt;second&lt;/b&gt;</p><p>&amp;lt; third</p>", NoteText.toHtml(text));
    this.assertEquals(text, NoteText.toText(NoteText.toHtml(text)));
    this.assertEquals("", NoteText.toHtml(" \n "));
  }

  /** Notes from Zotero */
  "test notes with a format"() {
    const { NoteText } = bibliograph.plugins.references;
    const note = "<div data-schema-version='9'><h1>Title</h1>\n<p>One<br>two <em>three</em></p><script>alert(1)</script></div>";
    this.assertEquals("Title\nOne\ntwo three", NoteText.toText(note));
    this.assertFalse(NoteText.isPlain(note));
    this.assertTrue(NoteText.isPlain("<div data-schema-version='9'><p>One<br/>two</p></div>"));
    this.assertTrue(NoteText.isPlain("no HTML, 1 < 2"));
  }
}
