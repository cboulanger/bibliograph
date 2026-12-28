/* global qxl */
/**
 * Shows a page of the manual.
 *
 * @typedef {{path: string, title: string, html: string, headings: bibliograph.plugins.manual.ContentsTree.Heading[],
 *   plugin: {name: string, version: string, is_running: boolean}|null, source: string, edit: string}} PageContent
 */
@qx.decorator.Class({
  events: {
    /** The user follows a link in the manual, `{page, anchor}` */
    openPage: "qx.event.type.Data",

    /** The user wants the address of a heading. The data are its anchor */
    copyAddress: "qx.event.type.Data"
  },
  include: [qx.locale.MTranslation]
})
class PageView extends qxl.mdeditor.Page {
  /** The signs beside the headings appear when the pointer is there. On touch screens they are always visible */
  static STYLE = `
    .qxl-page [data-copy] { margin-left: 0.4em; opacity: 0; text-decoration: none; }
    .qxl-page [data-anchor]:hover [data-copy], .qxl-page [data-copy]:focus { opacity: 0.6; }
    @media (hover: none) { .qxl-page [data-copy] { opacity: 0.6; } }
    .qxl-page [data-missing] { opacity: 0.75; }
  `;

  /** @type {(path: string) => string} */
  #getImage = () => "";

  constructor() {
    super();
    this.addListener("openLink", event => {
      const link = event.getData();
      const { page, section, copy } = link.dataset;
      if (copy !== undefined) {
        event.preventDefault();
        this.fireDataEvent("copyAddress", copy);
        link.textContent = "✓";
        window.setTimeout(() => (link.textContent = "#"), 1500);
      } else if (page) {
        event.preventDefault();
        this.fireDataEvent("openPage", { page, anchor: section });
      }
    });
  }

  /**
   * @param {PageContent} content
   * @param {string[]} words to highlight
   * @param {(path: string) => string} getImage returns the address of an image
   */
  showPage({ html }, words, getImage) {
    this.#getImage = getImage;
    this.showContent(html, words);
  }

  /**
   * @override
   * @param {Element} body
   */
  _prepare(body) {
    const { ownerDocument: document } = body;
    body.querySelectorAll("[data-image]").forEach(image => image.setAttribute("src", this.#getImage(image.dataset.image)));
    body.querySelectorAll("[data-missing]").forEach(element => element.append(` (${this.tr("not switched on here")})`));
    body.querySelectorAll("[data-anchor]").forEach(heading => {
      const link = document.createElement("a");
      link.dataset.copy = heading.dataset.anchor;
      link.href = "#";
      link.title = this.tr("Copy the link to this section").toString();
      link.textContent = "#";
      heading.append(link);
    });
    const style = document.createElement("style");
    style.textContent = PageView.STYLE;
    body.append(style);
  }
}
