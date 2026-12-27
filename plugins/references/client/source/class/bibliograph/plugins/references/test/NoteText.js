/** Unit tests of {@link bibliograph.plugins.references.NoteText} */
@qx.decorator.Class()
class NoteText extends qx.dev.unit.TestCase {
  /** Paragraphs become lines, and the format is lost */
  "test notes become text"() {
    const { NoteText } = bibliograph.plugins.references;
    const note = "<div data-schema-version='9'><h1>Title</h1>\n<p>One<br>two <em>three</em></p><script>alert(1)</script></div>";
    this.assertEquals("Title\nOne\ntwo three", NoteText.toText(note));
    this.assertEquals("First & <b>second</b>\n&lt; third", NoteText.toText("<p>First &amp; &lt;b&gt;second&lt;/b&gt;</p><p>&amp;lt; third</p>"));
    this.assertEquals("", NoteText.toText(""));
  }
}
