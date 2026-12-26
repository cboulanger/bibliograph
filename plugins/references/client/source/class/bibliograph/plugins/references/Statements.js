/**
 * Combines the changes of two users to the statements of an item. Knows nothing about widgets.
 *
 * @typedef {{predicate: string, kind: "item"|"iri"|"text", object: string, datatype: string, language: string}} Qualifier
 * @typedef {Qualifier & {id: string, subject: string, qualifiers: Qualifier[]}} Statement
 */
@qx.decorator.Class({ type: "static" })
class Statements {
  /**
   * What a statement says, without its qualifiers
   *
   * @param {Statement|Qualifier} statement
   * @returns {string}
   */
  static content({ subject = "", predicate, kind, object, datatype = "", language = "" }) {
    return JSON.stringify([subject, predicate, kind, object, datatype, language]);
  }

  /**
   * Applies one change to what another change has left. A statement with an ID is the same as long as it has this ID, a plain
   * one as long as it says the same. The qualifiers are combined too, so that two different ends of a period are both kept.
   *
   * @param {Statement[]} before what both changes are based on
   * @param {Statement[]} mine
   * @param {Statement[]} theirs what is stored now
   * @returns {Statement[]}
   */
  static merge(before, mine, theirs) {
    const { content } = Statements;
    const identity = statement => statement.id || content(statement);
    const find = (list, statement) => list.find(other => identity(other) === identity(statement));
    const kept = theirs
      .filter(statement => !find(before, statement) || find(mine, statement))
      .map(statement => Statements.#combine(find(before, statement), find(mine, statement), statement));
    // A further period of a statement has no ID yet, and says the same as another one
    const isFurther = (statement, index) =>
      !statement.id && statement.qualifiers.length > 0 && mine.slice(0, index).some(other => content(other) === content(statement));
    const added = mine.filter((statement, index) => {
      if (isFurther(statement, index)) {
        return true;
      }
      const old = find(before, statement);
      return !(old && Statements.#same(old, statement)) && !(find(theirs, statement) && (old || !statement.qualifiers.length));
    });
    return [...kept, ...added];
  }

  /**
   * @param {Statement|undefined} before
   * @param {Statement|undefined} mine
   * @param {Statement} theirs
   * @returns {Statement}
   */
  static #combine(before, mine, theirs) {
    if (!before || !mine || Statements.#same(before, mine)) {
      return theirs;
    }
    const { content } = Statements;
    const has = (list, qualifier) => list.some(other => content(other) === content(qualifier));
    const qualifiers = [
      ...theirs.qualifiers.filter(each => !has(before.qualifiers, each) || has(mine.qualifiers, each)),
      ...mine.qualifiers.filter(each => !has(before.qualifiers, each) && !has(theirs.qualifiers, each))
    ];
    const changed = content(before) === content(mine) ? theirs : mine;
    return { ...changed, qualifiers };
  }

  /**
   * @param {Statement} a
   * @param {Statement} b
   * @returns {boolean} whether both say the same, also with their qualifiers
   */
  static #same(a, b) {
    const { content } = Statements;
    const all = statement => JSON.stringify([content(statement), statement.qualifiers.map(content)]);
    return all(a) === all(b);
  }
}
