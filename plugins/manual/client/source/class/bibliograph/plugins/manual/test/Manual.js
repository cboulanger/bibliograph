/* global qxl */
/** Unit tests of the addresses, the history and the highlighting */
@qx.decorator.Class()
class Manual extends qx.dev.unit.TestCase {
  /**
   * @param {unknown} expected
   * @param {unknown} actual
   */
  #assertSame(expected, actual) {
    this.assertEquals(JSON.stringify(expected), JSON.stringify(actual));
  }

  /** The part `docs/` is left out, because nearly all pages have it */
  "test addresses lead back to the same place"() {
    const { Address } = bibliograph.plugins.manual;
    this.assertEquals("#manual=user-manual/searching.md:single-fields", Address.format("docs/user-manual/searching.md", "single-fields"));
    for (const page of ["docs/user-manual/searching.md", "plugins/manual/README.md"]) {
      for (const anchor of ["", "größe:1"]) {
        this.#assertSame({ page, anchor }, Address.parse(Address.format(page, anchor)));
      }
    }
  }

  /** Users can enter anything */
  "test other addresses"() {
    const { Address } = bibliograph.plugins.manual;
    this.assertNull(Address.parse("#item=books/1"));
    this.assertNull(Address.parse("#manual=%"));
    this.assertUndefined(Address.parse("#manual=").page);
  }

  /** As in a browser */
  "test history"() {
    const history = new bibliograph.plugins.manual.History();
    this.assertNull(history.go(-1));
    history.add("a", "");
    history.add("a", "");
    this.assertFalse(history.canGoBack);
    history.leave(70);
    history.add("b", "x");
    this.#assertSame({ page: "a", anchor: "", scrollTop: 70 }, history.go(-1));
    this.assertTrue(history.canGoForward);
    history.add("c", "");
    this.assertFalse(history.canGoForward);
    this.assertEquals("a", history.go(-1).page);
    history.dispose();
  }

  /** Only beginnings of words count, as for the search */
  "test highlighting"() {
    const { split } = qxl.mdeditor.Page;
    const marked = (text, words) => split.call(qxl.mdeditor.Page, text, words).filter(({ isMatch }) => isMatch).map(({ text: part }) => part);
    this.#assertSame(["Review", "review"], marked("Review the reviewers, not preview", ["review"]));
    this.#assertSame(["Résum"], marked("Résumé", ["resum"]));
    this.#assertSame(["re\u0301"], marked("re\u0301sume", ["re"]));
    this.#assertSame([], marked("Text", []));
    const text = "Größe und Maß, übers Jahr";
    this.assertEquals(text, split.call(qxl.mdeditor.Page, text, ["ma", "uber"]).map(({ text: part }) => part).join(""));
  }

  /** The texts can contain anything */
  "test results are escaped"() {
    const html = bibliograph.plugins.manual.ResultsList.highlight("<b>tag</b>", ["tag"]);
    this.assertFalse(html.includes("<b>"));
    this.assertTrue(html.includes(">tag</mark>"));
  }
}
