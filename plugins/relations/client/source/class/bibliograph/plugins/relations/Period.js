/**
 * The time in which a statement is true: turns what users enter into qualifiers, and back. Knows nothing about widgets.
 *
 * @typedef {bibliograph.plugins.references.Statements.Qualifier} Qualifier
 */
@qx.decorator.Class({ type: "static" })
class Period {
  static START = "http://schema.org/startDate";
  static END = "http://schema.org/endDate";

  static #XSD = "http://www.w3.org/2001/XMLSchema#";
  static #EDTF = "http://id.loc.gov/datatypes/edtf/EDTF";

  /**
   * @param {string} text `1990`, `1990-05`, `1990-05-03`, or an uncertain date in the format EDTF, such as `1990?`, `1990~` or
   *   `199X`
   * @returns {{object: string, datatype: string}|null} null if it is no date
   */
  static parse(text) {
    const object = text.trim();
    const [, year, month, day, mark] = object.match(/^([0-9X]{4})(?:-([0-9X]{2}))?(?:-([0-9X]{2}))?([?~%]?)$/) ?? [];
    if (!year) {
      return null;
    }
    const isKnown = part => part && !part.includes("X");
    if (isKnown(month) && (month < "01" || month > "12")) {
      return null;
    }
    if (isKnown(day)) {
      const date = isKnown(year) && isKnown(month) ? new Date(`${year}-${month}-${day}T00:00:00Z`) : null;
      // Some browsers take February 30 for a day in March
      const isWrong = date && (Number.isNaN(date.getTime()) || date.getUTCDate() !== Number(day));
      if (isWrong || day < "01" || day > "31") {
        return null;
      }
    }
    if (mark || object.includes("X")) {
      return { object, datatype: Period.#EDTF };
    }
    return { object, datatype: Period.#XSD + (day ? "date" : month ? "gYearMonth" : "gYear") };
  }

  /**
   * One end of the period as text. If two users have entered different dates, it contains both
   *
   * @param {Qualifier[]} qualifiers
   * @param {string} predicate `START` or `END`
   * @returns {string}
   */
  static text(qualifiers, predicate) {
    return qualifiers.filter(each => each.predicate === predicate).map(({ object }) => object).join(" / ");
  }

  /**
   * The qualifiers with another period
   *
   * @param {Qualifier[]} qualifiers
   * @param {string} start as entered, may be empty
   * @param {string} end
   * @returns {Qualifier[]|null} null if one of them is no date
   */
  static change(qualifiers, start, end) {
    const result = qualifiers.filter(({ predicate }) => predicate !== Period.START && predicate !== Period.END);
    for (const [predicate, text] of [[Period.START, start], [Period.END, end]]) {
      if (text.trim() === Period.text(qualifiers, predicate)) {
        result.push(...qualifiers.filter(each => each.predicate === predicate));
      } else if (text.trim()) {
        const date = Period.parse(text);
        if (!date) {
          return null;
        }
        result.push({ predicate, kind: "text", object: date.object, datatype: date.datatype, language: "" });
      }
    }
    return result;
  }
}
