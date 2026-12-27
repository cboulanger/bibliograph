/* global DOMParser */
/**
 * Cleans the HTML of notes: only elements and attributes from a list stay, everything else is removed. The list has what notes of
 * Zotero contain.
 *
 * @ignore(DOMParser)
 */
@qx.decorator.Class({ type: "static" })
class NoteHtml {
  /** Elements that stay, with their attributes */
  static #ALLOWED = {
    A: ["href", "title"], B: [], BLOCKQUOTE: [], BR: [], CODE: [], DEL: [], DIV: [], EM: [], H1: [], H2: [], H3: [], H4: [], H5: [], H6: [],
    HR: [], I: [], IMG: ["alt", "width", "height", "data-attachment-key"], LI: [], OL: ["start"], P: ["dir", "data-indent"], PRE: [], S: [], SPAN: [],
    STRIKE: [], STRONG: [], SUB: [], SUP: [], TABLE: [], TBODY: [], TD: ["colspan", "rowspan"], TFOOT: [], TH: ["colspan", "rowspan"], THEAD: [],
    TR: [], U: [], UL: []
  };

  /** Classes that the styles know */
  static #CLASSES = ["citation", "highlight", "math"];

  /** Properties of the attribute `style` that stay */
  static #STYLES = ["color", "background-color", "text-align", "text-decoration", "font-weight", "font-style"];

  /** Elements whose text is not part of the note either */
  static #DROPPED = ["SCRIPT", "STYLE", "TEMPLATE", "TITLE", "NOSCRIPT", "IFRAME", "OBJECT", "TEXTAREA", "SELECT"];

  static #HTML = "http://www.w3.org/1999/xhtml";

  /**
   * @param {string} html
   * @returns {HTMLElement} the body of a document of its own, in which nothing is executed or loaded
   */
  static clean(html) {
    const source = new DOMParser().parseFromString(html, "text/html");
    const target = new DOMParser().parseFromString("", "text/html");
    NoteHtml.#copy(source.body, target.body);
    return target.body;
  }

  /**
   * The page for the frame
   *
   * @param {HTMLElement} body what `clean` has returned
   * @param {string} style
   * @returns {string}
   */
  static page(body, style) {
    const policy = "default-src 'none'; img-src data:; style-src 'unsafe-inline'";
    return `<!DOCTYPE html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${policy}"><style>${style}</style></head><body>${body.innerHTML}</body></html>`;
  }

  /**
   * The pictures that are attachments of the note
   *
   * @param {HTMLElement} body what `clean` has returned
   * @returns {Array<{key: string, show: (address: string|null) => void}>} `show` changes the body
   */
  static pictures(body) {
    return [...body.querySelectorAll("img[data-attachment-key]")].map(picture => ({
      key: picture.getAttribute("data-attachment-key"),
      show: address => address && picture.setAttribute("src", address)
    }));
  }

  /**
   * Copies what is allowed
   *
   * @param {Node} from
   * @param {HTMLElement} to
   */
  static #copy(from, to) {
    for (const node of from.childNodes) {
      if (node.nodeType === 3) {
        to.append(node.data);
      } else if (node.nodeType === 1 && node.namespaceURI === NoteHtml.#HTML && !NoteHtml.#DROPPED.includes(node.nodeName)) {
        const attributes = Object.hasOwn(NoteHtml.#ALLOWED, node.nodeName) ? NoteHtml.#ALLOWED[node.nodeName] : null;
        // The content of unknown elements stays
        const target = attributes ? to.appendChild(to.ownerDocument.createElement(node.nodeName)) : to;
        if (attributes) {
          NoteHtml.#copyAttributes(node, target, attributes);
        }
        NoteHtml.#copy(node, target);
      }
    }
  }

  /**
   * @param {HTMLElement} from
   * @param {HTMLElement} to
   * @param {string[]} allowed
   */
  static #copyAttributes(from, to, allowed) {
    allowed.filter(name => from.hasAttribute(name)).forEach(name => to.setAttribute(name, from.getAttribute(name)));
    if (from.nodeName === "A") {
      if (/^(https?:\/\/|mailto:|zotero:\/\/)/i.test(to.getAttribute("href") ?? "")) {
        to.setAttribute("target", "_blank");
        to.setAttribute("rel", "noopener noreferrer");
      } else {
        to.removeAttribute("href");
      }
    }
    NoteHtml.#CLASSES.filter(name => from.classList.contains(name)).forEach(name => to.classList.add(name));
    for (const name of NoteHtml.#STYLES) {
      const value = from.style.getPropertyValue(name);
      if (value && (!value.includes("(") || /^rgba?\([\d., %/]*\)$/.test(value))) {
        to.style.setProperty(name, value);
      }
    }
  }
}
