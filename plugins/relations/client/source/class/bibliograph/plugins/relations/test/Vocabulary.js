/** Unit tests of {@link bibliograph.plugins.relations.Vocabulary} */
@qx.decorator.Class()
class Vocabulary extends qx.dev.unit.TestCase {
  "test labels"() {
    const terms = [{ iri: "http://x.org/cites", labels: { en: "cites", de: "zitiert" }, inverse: { en: "is cited by" }, expects: "item" }];
    const vocabularies = [{ prefix: "x", namespace: "http://x.org/", label: "X", acronym: "X", terms }];
    const vocabulary = new bibliograph.plugins.relations.Vocabulary(vocabularies, "de");
    this.assertEquals("zitiert", vocabulary.label("http://x.org/cites"));
    this.assertEquals("is cited by", vocabulary.label("http://x.org/cites", true), "English if there is no translation");
    this.assertEquals("x:other", vocabulary.label("http://x.org/other"));
    this.assertEquals("http://y.org/z", vocabulary.label("http://y.org/z"));
    this.assertEquals("http://x.org/other", vocabulary.expand(" x:other "));
    this.assertEquals("http://y.org/z", vocabulary.expand("http://y.org/z"));
    this.assertEquals("y:z", vocabulary.expand("y:z"));
    this.assertEquals("X", vocabulary.acronym("http://x.org/other"));
    this.assertEquals("", vocabulary.acronym("http://y.org/z"));
  }

  "test search"() {
    const term = (name, en, de) => ({ iri: `http://x.org/${name}`, labels: { en, de }, inverse: {}, expects: "item" });
    const terms = [term("a", "is cited by", "wird zitiert von"), term("b", "cites", "zitiert"), term("c", "cites as evidence", "zitiert als Beleg")];
    const offered = new bibliograph.plugins.relations.Vocabulary(
      [{ prefix: "x", namespace: "http://x.org/", label: "X", acronym: "Xy", terms }],
      "de"
    ).terms();
    const find = text => bibliograph.plugins.relations.Vocabulary.find(offered, text).map(({ short }) => short);
    this.assertArrayEquals(["x:b", "x:c", "x:a"], find("Zitiert"), "What begins with the text comes first");
    this.assertArrayEquals(["x:c"], find("beleg zit"));
    this.assertArrayEquals(["x:c"], find("evidence"), "In another language");
    this.assertArrayEquals(["x:a", "x:b", "x:c"], find("xy"));
    this.assertArrayEquals(["x:b"], find("x:b"));
    this.assertArrayEquals([], find("elegt"), "Only the beginning of words counts");
    this.assertArrayEquals(["x:a", "x:b", "x:c"], find(""));
    this.assertArrayEquals([], find("(.*"));
  }
}
