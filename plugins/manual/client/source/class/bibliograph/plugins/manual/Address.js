/**
 * The part of the address that opens a page of the manual, such as `#manual=user-manual/searching.md:single-fields`
 */
@qx.decorator.Class({ type: "static" })
class Address {
  static START = "#manual=";

  /**
   * @param {string} page path in the repository
   * @param {string} [anchor]
   * @returns {string}
   */
  static format(page, anchor) {
    const path = page.replace(/^docs\//, "").split("/").map(encodeURIComponent).join("/");
    return Address.START + path + (anchor ? `:${encodeURIComponent(anchor)}` : "");
  }

  /**
   * @param {string} hash
   * @returns {{page: string|undefined, anchor: string}|null} null if it is about something else. Without a page, the manual opens where
   *   the user has left it
   */
  static parse(hash) {
    if (!hash.startsWith(Address.START)) {
      return null;
    }
    let path;
    let anchor;
    try {
      [path, anchor = ""] = hash.slice(Address.START.length).split(":").map(decodeURIComponent);
    } catch {
      return null; // Not a valid address
    }
    return { page: path ? (path.startsWith("plugins/") ? path : `docs/${path}`) : undefined, anchor };
  }
}
