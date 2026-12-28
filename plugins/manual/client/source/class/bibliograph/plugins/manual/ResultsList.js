/* global qxl */
/**
 * The sections that a search has found
 *
 * @typedef {{path: string, title: string, group: string, heading: string, anchor: string, excerpt: string}} FoundSection
 */
@qx.decorator.Class({
  events: {
    /** The user has chosen a section, `{page, anchor}` */
    openPage: "qx.event.type.Data",

    /** The user wants to return to the search field */
    leave: "qx.event.type.Event"
  }
})
class ResultsList extends qx.ui.form.List {
  constructor() {
    super();
    this.addListener("changeSelection", event => {
      const place = event.getData()[0]?.getModel();
      if (place) {
        this.fireDataEvent("openPage", place);
      }
    });
    this.addListener("keypress", event => {
      const isFirst = this.getSelection()[0] === this.getChildren()[0];
      if (event.getKeyIdentifier() === "Up" && isFirst) {
        event.stop();
        this.fireEvent("leave");
      }
    }, this, true);
  }

  /**
   * @param {FoundSection[]} sections
   * @param {string[]} words to highlight
   */
  showSections(sections, words) {
    this.resetSelection();
    this.removeAll().forEach(child => child.destroy());
    let page = null;
    for (const { path, title, heading, anchor, excerpt } of sections) {
      const mark = text => ResultsList.highlight(text, words);
      const lines = [];
      if (path !== page || !heading) {
        lines.push(`<b>${mark(title)}</b>`);
      }
      if (heading) {
        lines.push(mark(heading));
      }
      if (excerpt) {
        lines.push(`<small style="opacity: 0.75">${mark(excerpt)}</small>`);
      }
      const item = new qx.ui.form.ListItem(lines.join("<br>"), null, { page: path, anchor }).set({ rich: true });
      item.getChildControl("label").set({ wrap: true });
      this.add(item);
      page = path;
    }
  }

  /** Opens the first section, or the next one if a section is selected already */
  selectNext() {
    const children = this.getChildren();
    const next = children[children.indexOf(this.getSelection()[0]) + 1];
    if (next) {
      this.setSelection([next]);
    }
  }

  /**
   * @param {string} text
   * @param {string[]} words
   * @returns {string} HTML
   */
  static highlight(text, words) {
    const { escape } = qx.bom.String;
    return qxl.mdeditor.Page.split(text, words)
      .map(({ text: part, isMatch }) => (isMatch ? `<mark style="color: inherit; background: #f5c51866">${escape(part)}</mark>` : escape(part)))
      .join("");
  }
}
