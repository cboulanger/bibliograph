/**
 * The catalogues in which an item is found, with its call numbers there. They are statements of the item, so there can be any
 * number of them. Knows nothing about widgets.
 *
 * A statement says that the item is held by an entry of an authority file, or by a name without a link. The name to show and
 * the call number are said about this statement. The fields of the item have only the first catalogue and call number, for
 * citations and for other systems.
 *
 * @typedef {{name: string, pid: string|null, callNumber: string,
 *   statement: bibliograph.plugins.references.Statements.Statement|null}} Holding
 *   `statement` is the stored one, or null if the entry is new
 */
@qx.define.Class({ type: "static" })
class Holdings {
  /** The fields that are hidden while there are entries */
  static FIELDS = ["libraryCatalog", "callNumber"];

  static HELD_BY = "http://id.loc.gov/ontologies/bibframe/heldBy";
  static NAME = "http://schema.org/name";
  static CALL_NUMBER = "http://purl.org/dc/terms/identifier";

  /**
   * @param {bibliograph.plugins.references.Statements.Statement[]} [statements]
   * @returns {Holding[]}
   */
  static read(statements = []) {
    return statements.filter(Holdings.#isHolding).map(statement => {
      const text = wanted => statement.qualifiers.find(({ predicate, kind }) => predicate === wanted && kind === "text")?.object ?? "";
      const pid = statement.kind === "iri" ? statement.object : null;
      return { name: pid ? text(Holdings.NAME) || pid : statement.object, pid, callNumber: text(Holdings.CALL_NUMBER), statement };
    });
  }

  /**
   * @param {bibliograph.plugins.references.Statements.Statement[]} statements all of the item
   * @param {Holding[]} holdings what replaces those of the item. Entries without a name are left out
   * @returns {bibliograph.plugins.references.Statements.Statement[]}
   */
  static write(statements, holdings) {
    const others = statements.filter(statement => !Holdings.#isHolding(statement));
    return [...others, ...holdings.filter(({ name, pid }) => name || pid).map(Holdings.#statementOf)];
  }

  /**
   * Whether a statement is about the item itself, and not about something else
   *
   * @param {bibliograph.plugins.references.Statements.Statement} statement
   * @returns {boolean}
   */
  static #isHolding({ predicate, subject, kind }) {
    return predicate === Holdings.HELD_BY && !subject && kind !== "item";
  }

  /**
   * @param {Holding} holding
   * @returns {bibliograph.plugins.references.Statements.Statement}
   */
  static #statementOf({ name, pid, callNumber, statement }) {
    const { HELD_BY, NAME, CALL_NUMBER } = Holdings;
    const text = (predicate, object) => ({ predicate, kind: "text", object, datatype: "", language: "" });
    // What users have added on the page of the relations stays
    const others = statement?.qualifiers.filter(each => each.kind !== "text" || ![NAME, CALL_NUMBER].includes(each.predicate)) ?? [];
    const qualifiers = [...(pid && name !== pid ? [text(NAME, name)] : []), ...(callNumber ? [text(CALL_NUMBER, callNumber)] : []), ...others];
    return {
      predicate: HELD_BY,
      kind: pid ? "iri" : "text",
      object: pid ?? name,
      datatype: "",
      language: "",
      id: statement?.id ?? "",
      subject: "",
      qualifiers
    };
  }
}
