/* global DOMParser */
/**
 * Turns notes into plain text, for lists and questions. Notes are HTML, as in Zotero.
 *
 * @ignore(DOMParser)
 */
@qx.decorator.Class({ type: "static" })
class NoteText {
  static #BLOCKS = ["P", "DIV", "LI", "UL", "OL", "H1", "H2", "H3", "H4", "H5", "H6", "BLOCKQUOTE", "PRE", "TR"];

  static #HIDDEN = ["SCRIPT", "STYLE", "TEMPLATE"];

  /**
   * The text of a note. Paragraphs become lines.
   *
   * @param {string} html
   * @returns {string}
   */
  static toText(html) {
    const parts = [];
    const read = node => {
      if (node.nodeName === "#text") {
        parts.push(node.data.replaceAll("\n", " "));
      } else if (node.nodeName === "BR") {
        parts.push("\n");
      } else if (!NoteText.#HIDDEN.includes(node.nodeName)) {
        const isBlock = NoteText.#BLOCKS.includes(node.nodeName);
        if (isBlock) {
          parts.push("\n");
        }
        node.childNodes.forEach(read);
        if (isBlock) {
          parts.push("\n");
        }
      }
    };
    read(NoteText.#parse(html));
    const lines = parts.join("").split("\n").map(line => line.split(/[ \t]+/).join(" ").trim());
    return lines.filter(Boolean).join("\n");
  }

  /**
   * @param {string} html
   * @returns {HTMLElement} not part of the page, so nothing in it is executed or loaded
   */
  static #parse(html) {
    return new DOMParser().parseFromString(html, "text/html").body;
  }
}
