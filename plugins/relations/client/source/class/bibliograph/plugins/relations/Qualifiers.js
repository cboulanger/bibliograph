/**
 * What is said about a relation, such as a page or the time in which it is true: turns what users enter into qualifiers, and
 * back. Knows nothing about widgets.
 *
 * @typedef {bibliograph.plugins.references.Statements.Qualifier} Qualifier
 * @typedef {{predicate: string, text: string, original: Qualifier|null}} Entry what a line of the form contains. `original` is
 *   the qualifier that the line has shown first
 */
@qx.decorator.Class({ type: "static" })
class Qualifiers {
  /**
   * The qualifiers in the lines of a form. Lines without a text are left out, and those that have not changed stay exactly as
   * they were, also if the form cannot show everything about them
   *
   * @param {Entry[]} entries
   * @param {(predicate: string) => boolean} isDate whether a predicate needs a date
   * @returns {{qualifiers: Qualifier[], problem: "predicate"|"date"|null}}
   */
  static read(entries, isDate) {
    const { Period, Vocabulary } = bibliograph.plugins.relations;
    const qualifiers = [];
    for (const { predicate, text, original } of entries) {
      const object = text.trim();
      if (!object) {
        continue;
      }
      if (original?.predicate === predicate && original.object === object) {
        qualifiers.push(original);
        continue;
      }
      if (!Vocabulary.isIri(predicate)) {
        return { qualifiers: [], problem: "predicate" };
      }
      if (isDate(predicate)) {
        const date = Period.parse(object);
        if (!date) {
          return { qualifiers: [], problem: "date" };
        }
        qualifiers.push({ predicate, kind: "text", object: date.object, datatype: date.datatype, language: "" });
        continue;
      }
      const isAddress = /^(https?:\/\/|urn:)/.test(object) && Vocabulary.isIri(object);
      qualifiers.push({ predicate, kind: isAddress ? "iri" : "text", object, datatype: "", language: "" });
    }
    return { qualifiers, problem: null };
  }

  /**
   * The kind of qualifier that a new line proposes: the first one that is not used yet. For citations, places in the text
   * come first, for all others the time
   *
   * @param {Array<{iri: string, isDate: boolean}>} terms
   * @param {string} predicate of the relation
   * @param {string[]} used
   * @returns {string}
   */
  static propose(terms, predicate, used) {
    const isCitation = predicate.startsWith("http://purl.org/spar/cito/");
    const sorted = [...terms.filter(term => term.isDate !== isCitation), ...terms.filter(term => term.isDate === isCitation)];
    return (sorted.find(({ iri }) => !used.includes(iri)) ?? sorted[0])?.iri ?? "";
  }
}
