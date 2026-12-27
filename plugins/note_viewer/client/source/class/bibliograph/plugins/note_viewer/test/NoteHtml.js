/** Unit tests of {@link bibliograph.plugins.note_viewer.NoteHtml} */
@qx.decorator.Class()
class NoteHtml extends qx.dev.unit.TestCase {
  /**
   * @param {string} html
   * @returns {string}
   */
  #clean(html) {
    return bibliograph.plugins.note_viewer.NoteHtml.clean(html).innerHTML;
  }

  /** Formats of Zotero stay */
  "test formats"() {
    const note = `<h1>A</h1><p>H<sub>2</sub>O <u>b</u> <span class="highlight">c</span></p><pre class="math">$$x$$</pre>`;
    this.assertEquals(note, this.#clean(note));
    this.assertEquals(`<span style="color: red;">a</span>`, this.#clean(`<span style="color: red; position: fixed; background-image: url(https://a.org)" id="x">a</span>`));
    this.assertEquals("<p>a</p>", this.#clean("<article><p onclick='x()'>a</p></article>"));
  }

  /** Nothing can run, load or lead somewhere else */
  "test dangerous content"() {
    this.assertEquals("", this.#clean("<script>a</script><style>b</style><iframe src='x'>c</iframe><noscript><p>d</p></noscript>"));
    this.assertEquals("<img>", this.#clean("<img src='https://a.org/x.png' srcset='y' onerror='z()'>"));
    this.assertEquals("<a>a</a>", this.#clean("<a href=' java\nscript:alert(1)'>a</a>"));
    this.assertEquals("", this.#clean("<svg><a xlink:href='javascript:x'></a></svg><meta http-equiv='refresh' content='0'><base href='//a.org'>"));
    this.assertEquals("a", this.#clean("<form action='//a.org'><button>a</button></form>"));
  }

  /** Pictures come from attachments */
  "test pictures"() {
    const { NoteHtml: Html } = bibliograph.plugins.note_viewer;
    const body = Html.clean("<img data-attachment-key='ABCD2345' width='10'>");
    const [picture] = Html.pictures(body);
    this.assertEquals("ABCD2345", picture.key);
    picture.show("data:image/png;base64,AA");
    this.assertTrue(Html.page(body, "").includes(`src="data:image/png;base64,AA"`));
  }
}
