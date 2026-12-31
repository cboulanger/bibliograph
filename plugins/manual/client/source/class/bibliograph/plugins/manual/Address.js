/**
 * The part of the address that opens a page of the manual, such as `#manual=user-manual/searching.md:single-fields`
 */
@qx.define.Class({ type: "static" })
class Address {
  /** Name of the parameter */
  static NAME = "manual";

  /**
   * @param {string} page path in the repository
   * @param {string} [anchor]
   * @returns {string}
   */
  static format(page, anchor) {
    const path = page.replace(/^docs\//, "").split("/").map(encodeURIComponent).join("/");
    return `#${Address.NAME}=${path}` + (anchor ? `:${encodeURIComponent(anchor)}` : "");
  }

  /**
   * @param {string} value of the parameter
   * @returns {{page: string|undefined, anchor: string}|null} null if it is no valid address. Without a page, the manual opens where
   *   the user has left it
   */
  static parse(value) {
    let path;
    let anchor;
    try {
      [path, anchor = ""] = value.split(":").map(decodeURIComponent);
    } catch {
      return null; // Not a valid address
    }
    return { page: path ? (path.startsWith("plugins/") ? path : `docs/${path}`) : undefined, anchor };
  }
}
