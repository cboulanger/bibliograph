/** Unit tests of {@link bibliograph.plugins.relations.Vocabulary} */
@qx.decorator.Class()
class Vocabulary extends qx.dev.unit.TestCase {
  "test labels"() {
    const terms = [{ iri: "http://x.org/cites", labels: { en: "cites", de: "zitiert" }, inverse: { en: "is cited by" }, expects: "item" }];
    const vocabularies = [{ prefix: "x", namespace: "http://x.org/", label: "X", terms }];
    const vocabulary = new bibliograph.plugins.relations.Vocabulary(vocabularies, "de");
    this.assertEquals("zitiert", vocabulary.label("http://x.org/cites"));
    this.assertEquals("is cited by", vocabulary.label("http://x.org/cites", true), "English if there is no translation");
    this.assertEquals("x:other", vocabulary.label("http://x.org/other"));
    this.assertEquals("http://y.org/z", vocabulary.label("http://y.org/z"));
    this.assertEquals("http://x.org/other", vocabulary.expand(" x:other "));
    this.assertEquals("http://y.org/z", vocabulary.expand("http://y.org/z"));
    this.assertEquals("y:z", vocabulary.expand("y:z"));
  }
}
