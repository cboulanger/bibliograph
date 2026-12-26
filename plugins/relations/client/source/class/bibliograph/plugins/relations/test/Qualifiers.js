/** Unit tests of {@link bibliograph.plugins.relations.Qualifiers} */
@qx.decorator.Class()
class Qualifiers extends qx.dev.unit.TestCase {
  static PAGE = "http://purl.org/ontology/bibo/pages";
  static START = "http://schema.org/startDate";

  "test what users enter"() {
    const { Qualifiers } = bibliograph.plugins.relations;
    const { PAGE, START } = bibliograph.plugins.relations.test.Qualifiers;
    const original = { predicate: PAGE, kind: "text", object: "iv", datatype: "x:roman", language: "" };
    const read = (...lines) =>
      Qualifiers.read(lines.map(([predicate, text, before]) => ({ predicate, text, original: before ?? null })), iri => iri === START);
    const { qualifiers, problem } = read(
      [PAGE, " iv ", original],
      [PAGE, "4", original],
      [PAGE, " "],
      [START, "1990-05"],
      ["http://x.org/source", "https://example.org/a"],
      ["http://x.org/note", "https: no address"]
    );
    this.assertNull(problem);
    this.assertIdentical(original, qualifiers[0], "Nothing has changed");
    this.assertJsonEquals(
      [["text", "4"], ["text", "1990-05"], ["iri", "https://example.org/a"], ["text", "https: no address"]],
      qualifiers.slice(1).map(({ kind, object }) => [kind, object])
    );
    this.assertEquals("http://www.w3.org/2001/XMLSchema#gYearMonth", qualifiers[2].datatype);
    this.assertEquals("date", read([START, "some day"]).problem);
    this.assertEquals("predicate", read(["page", "4"]).problem);
  }

  "test the proposal depends on the relation"() {
    const { propose } = bibliograph.plugins.relations.Qualifiers;
    const { PAGE, START } = bibliograph.plugins.relations.test.Qualifiers;
    const terms = [{ iri: PAGE, isDate: false }, { iri: START, isDate: true }];
    const cites = "http://purl.org/spar/cito/cites";
    this.assertEquals(PAGE, propose(terms, cites, []));
    this.assertEquals(START, propose(terms, cites, [PAGE]));
    this.assertEquals(PAGE, propose(terms, cites, [PAGE, START]));
    this.assertEquals(START, propose(terms, "http://schema.org/memberOf", []));
    this.assertEquals("", propose([], cites, []));
  }
}
