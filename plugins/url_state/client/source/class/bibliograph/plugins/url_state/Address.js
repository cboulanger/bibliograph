/**
 * The part of the page's address after the `#`, such as `#library=books&item=AB12CD34`
 */
@qx.define.Class({ type: "static" })
class Address {
  /**
   * @param {string} hash with the `#`
   * @returns {Map<string, string>} the values by the names of the parameters. Those that are empty or cannot be read are missing
   */
  static parse(hash) {
    const values = new Map();
    for (const [name, value] of Address.#split(hash)) {
      try {
        const text = decodeURIComponent(value);
        if (text) {
          values.set(name, text);
        }
      } catch {
        // Not a valid address. Users can enter anything
      }
    }
    return values;
  }

  /**
   * @param {string} hash the present address
   * @param {Set<string>} known names of the parameters to replace. All others stay, because they are for somebody else
   * @param {Map<string, string>} values the new ones
   * @returns {string} with the `#`, or empty
   */
  static replace(hash, known, values) {
    const own = [...values].map(([name, value]) => `${name}=${encodeURIComponent(value)}`);
    const others = Address.#split(hash).filter(([name]) => !known.has(name)).map(([, , text]) => text);
    const all = [...own, ...others].join("&");
    return all ? `#${all}` : "";
  }

  /**
   * @param {string} hash
   * @returns {Array<[string, string, string]>} name, value, and both together, as they are written there
   */
  static #split(hash) {
    return hash.slice(1).split("&").filter(Boolean).map(text => {
      const end = text.includes("=") ? text.indexOf("=") : text.length;
      return [text.slice(0, end), text.slice(end + 1), text];
    });
  }
}
