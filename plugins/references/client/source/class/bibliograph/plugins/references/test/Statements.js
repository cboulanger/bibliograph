/** Unit tests of {@link bibliograph.plugins.references.Statements} */
@qx.decorator.Class()
class Statements extends qx.dev.unit.TestCase {
  /**
   * @param {string} object
   * @param {string} [id]
   * @param {string[]} [years]
   * @returns {bibliograph.plugins.references.Statements.Statement}
   */
  static #to(object, id = "", years = []) {
    const qualifiers = years.map(year => ({ predicate: "x:end", kind: "text", object: year, datatype: "", language: "" }));
    return { predicate: "x:cites", kind: "item", object, datatype: "", language: "", id, subject: "", qualifiers };
  }

  /**
   * @param {bibliograph.plugins.references.Statements.Statement[]} statements
   * @returns {string} for example `A B(1990)`
   */
  static #text(statements) {
    return statements.map(({ object, qualifiers }) => object + (qualifiers.length ? `(${qualifiers.map(each => each.object)})` : "")).join(" ");
  }

  /**
   * @param {string} expected
   * @param {bibliograph.plugins.references.Statements.Statement[][]} versions before, mine and theirs
   */
  #check(expected, versions) {
    this.assertEquals(expected, Statements.#text(bibliograph.plugins.references.Statements.merge(...versions)));
  }

  "test changes of both users are kept"() {
    const [a, b, c, d] = ["A", "B", "C", "D"].map(name => Statements.#to(name));
    this.#check("B C D", [[a, b], [b, d], [a, b, c]]);
    this.#check("A B", [[a], [a, b], [a, b]]);
    this.#check("", [[a], [], [a]]);
    this.#check("B", [[a, b], [a, b], [b]]);
  }

  "test qualifiers"() {
    const to = (...args) => Statements.#to(...args);
    // A plain statement gets its first period
    this.#check("A(1990)", [[to("A")], [to("A", "", ["1990"])], [to("A")]]);
    // Two ends of the same period are both kept
    this.#check("A(1995,1996)", [[to("A", "1", ["1990"])], [to("A", "1", ["1996"])], [to("A", "1", ["1995"])]]);
    // A further period of the same statement
    this.#check("A A(1990)", [[to("A")], [to("A"), to("A", "", ["1990"])], [to("A")]]);
    this.#check("A(1990) A(2001)", [
      [to("A", "1", ["1990"])],
      [to("A", "1", ["1990"]), to("A", "", ["2001"])],
      [to("A", "1", ["1990"])]
    ]);
    // Another object, while somebody else changes the period
    this.#check("B(1995)", [[to("A", "1", ["1990"])], [to("B", "1", ["1990"])], [to("A", "1", ["1995"])]]);
    // Removed here, or there
    this.#check("", [[to("A", "1", ["1990"])], [], [to("A", "1", ["1995"])]]);
    this.#check("A(1996)", [[to("A", "1", ["1990"])], [to("A", "1", ["1996"])], []]);
  }
}
