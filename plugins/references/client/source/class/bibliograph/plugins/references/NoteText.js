/* global DOMParser */
/**
 * Turns notes into plain text and back. Notes are HTML, as in Zotero, but the editor has only plain text.
 *
 * @ignore(DOMParser)
 */
@qx.decorator.Class({ name: "bibliograph.plugins.references.NoteText", type: "static" })
class NoteText {
  /** Elements that plain text can stand for */
  static #PLAIN = ["P", "DIV", "BR"];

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
   * A note with a paragraph for each line
   *
   * @param {string} text
   * @returns {string}
   */
  static toHtml(text) {
    const escape = line => line.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
    return text.split("\n").map(line => line.trim()).filter(Boolean).map(line => `<p>${escape(line)}</p>`).join("");
  }

  /**
   * Whether plain text can stand for a note without losing anything
   *
   * @param {string} html
   * @returns {boolean}
   */
  static isPlain(html) {
    return [...NoteText.#parse(html).querySelectorAll("*")].every(({ nodeName }) => NoteText.#PLAIN.includes(nodeName));
  }

  /**
   * @param {string} html
   * @returns {HTMLElement} not part of the page, so nothing in it is executed or loaded
   */
  static #parse(html) {
    return new DOMParser().parseFromString(html, "text/html").body;
  }
}
