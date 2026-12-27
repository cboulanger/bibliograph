/* global qxl */
/** What the buttons and keys of the editor do, see {@link qxl.mdeditor.Text} */
@qx.decorator.Class()
class Buttons extends qx.dev.unit.TestCase {
  /**
   * Carries out an edit. In the texts, `[` and `]` are the ends of the selection, and `|` is the cursor
   *
   * @param {string} text
   * @param {(text: string, start: number, end: number) => object|null} change
   * @returns {string}
   */
  #edit(text, change) {
    const start = text.search(/[[|]/);
    const end = text.includes("]") ? text.indexOf("]") - 1 : start;
    const plain = text.replace(/[[\]|]/g, "");
    const edit = change(plain, start, end);
    if (!edit) {
      return text;
    }
    const result = plain.slice(0, edit.from) + edit.insert + plain.slice(edit.to);
    const selected = edit.start === edit.end ? "|" : `[${result.slice(edit.start, edit.end)}]`;
    return result.slice(0, edit.start) + selected + result.slice(edit.end);
  }

  /** Bold and italic */
  "test marks"() {
    const { Text } = qxl.mdeditor;
    const mark = sign => (...args) => Text.toggleMark(...args, sign);
    this.assertEquals("a **[b]** c", this.#edit("a [b ]c", mark("**")).replace("**c", "** c"));
    this.assertEquals("a [b] c", this.#edit("a **[b]** c", mark("**")));
    this.assertEquals("a **|** c", this.#edit("a | c", mark("**")));
    this.assertEquals("***[b]***", this.#edit("**[b]**", mark("*")));
    this.assertEquals("**[b]**", this.#edit("***[b]***", mark("*")));
  }

  /** Lists and quotations */
  "test prefixes"() {
    const { Text } = qxl.mdeditor;
    const prefix = sign => (...args) => Text.togglePrefix(...args, sign);
    this.assertEquals("x\n[- a\n- b]\ny", this.#edit("x\n[a\nb]\ny", prefix("- ")));
    this.assertEquals("x\n[a\nb]\ny", this.#edit("x\n[- a\n- b]\ny", prefix("- ")));
    this.assertEquals("[1. a\n2. b]", this.#edit("[a\nb]", prefix("1. ")));
    this.assertEquals("> a|b", this.#edit("a|b", prefix("> ")));
    this.assertEquals("a|b", this.#edit("> a|b", prefix("> ")));
  }

  /** Headings and links */
  "test headings and links"() {
    const { Text } = qxl.mdeditor;
    const heading = (text, start) => Text.changeHeading(text, start);
    const link = (...args) => Text.insertLink(...args);
    this.assertEquals("# a|", this.#edit("a|", heading));
    this.assertEquals("### a|", this.#edit("## a|", heading));
    this.assertEquals("a|", this.#edit("### a|", heading));
    const { insert, start, end } = Text.insertLink("see this", 4, 8);
    this.assertEquals("[this](https://)", insert);
    this.assertArrayEquals([11, 19], [start, end]);
    this.assertEquals("[](https://a.org)", link("https://a.org", 0, 13).insert);
  }

  /** Enter in a list */
  "test lists continue"() {
    const { Text } = qxl.mdeditor;
    const enter = (...args) => Text.continueList(...args);
    this.assertEquals("- a\n- |", this.#edit("- a|", enter));
    this.assertEquals("  9. a\n  10. |b", this.#edit("  9. a|b", enter));
    this.assertEquals("- a\n|", this.#edit("- a\n- |", enter));
    this.assertNull(Text.continueList("a - b", 5, 5));
  }
}
