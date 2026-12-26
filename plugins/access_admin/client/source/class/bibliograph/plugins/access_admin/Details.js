/**
 * The fields of an entry, in two columns. Each widget has an object ID below this one.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.access_admin.Details" })
class Details extends qx.ui.container.Composite {
  /** Longer labels are wrapped */
  static LABEL_WIDTH = 180;

  #row = 0;

  /** @type {qx.ui.core.Widget[]} */
  #named = [];

  constructor() {
    super(new qx.ui.layout.Grid(10, 6));
    this.getLayout().setColumnFlex(1, 1);
    this.getLayout().setColumnMaxWidth(0, Details.LABEL_WIDTH);
  }

  /** Removes everything */
  clear() {
    this.#named.forEach(widget => this.removeOwnedQxObject(widget));
    this.#named = [];
    this.removeAll().forEach(widget => widget.destroy());
    this.#row = 0;
  }

  /**
   * Adds a widget with a label.
   *
   * @template {qx.ui.core.Widget} W
   * @param {string} id
   * @param {string} label
   * @param {W} widget
   * @returns {W} the widget
   */
  addField(id, label, widget) {
    this.#addLabel(label);
    this.add(widget, { row: this.#row++, column: 1 });
    return this.#name(id, widget);
  }

  /**
   * Adds a heading.
   *
   * @param {string} text
   */
  addHeading(text) {
    const label = new qx.ui.basic.Label(text).set({ font: "bold", paddingTop: 12 });
    this.add(label, { row: this.#row++, column: 0, colSpan: 2 });
  }

  /**
   * Adds a paragraph.
   *
   * @param {string} text plain text. Addresses in it become links. Nothing is added if it is empty
   * @param {number} [column] 1 to place it below the fields
   */
  addText(text, column = 0) {
    if (String(text)) {
      const label = new qx.ui.basic.Label(Details.#toHtml(String(text))).set({ rich: true, wrap: true, selectable: true });
      this.add(label, { row: this.#row++, column, colSpan: 2 - column });
    }
  }

  /**
   * Adds a link that opens in a new tab of the browser.
   *
   * @param {string} id
   * @param {string|qx.locale.LocalizedString} text
   * @param {string} address
   */
  addLink(id, text, address) {
    const escape = value => qx.bom.String.escape(String(value));
    const link = `<a href="${escape(address)}" target="_blank" rel="noopener noreferrer" style="color: inherit">${escape(text)}</a>`;
    this.addWide(id, new qx.ui.basic.Label(link).set({ rich: true, textColor: "link" }));
  }

  /**
   * Adds widgets side by side.
   *
   * @param {Array<{id?: string, widget: qx.ui.core.Widget}>} widgets those with an ID get it as object ID
   * @param {string} [label]
   */
  addRow(widgets, label) {
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(6));
    widgets.forEach(({ id, widget }) => {
      row.add(widget.set({ alignY: "middle" }));
      if (id) {
        this.#name(id, widget);
      }
    });
    if (label) {
      this.#addLabel(label);
    }
    this.add(row, { row: this.#row++, column: label ? 1 : 0, colSpan: label ? 1 : 2 });
  }

  /**
   * Adds a widget that takes both columns.
   *
   * @param {string} id
   * @param {qx.ui.core.Widget} widget
   */
  addWide(id, widget) {
    this.add(this.#name(id, widget), { row: this.#row++, column: 0, colSpan: 2 });
  }

  /**
   * @param {string} text plain text
   * @returns {string} HTML in which addresses that start with `https://` are links, which open in a new tab
   */
  static #toHtml(text) {
    const { escape } = qx.bom.String;
    return text
      .split(" ")
      .map(word => {
        if (!word.startsWith("https://")) {
          return escape(word);
        }
        // The end of a sentence does not belong to the address
        const end = [...word].findLastIndex(letter => !".,;:!?)".includes(letter)) + 1;
        const address = escape(word.slice(0, end));
        return `<a href="${address}" target="_blank" rel="noopener noreferrer">${address}</a>${escape(word.slice(end))}`;
      })
      .join(" ");
  }

  /**
   * Adds a label at the left of the present row
   *
   * @param {string|qx.locale.LocalizedString} text
   */
  #addLabel(text) {
    // Translated texts are no strings, and change with the language. The others may come from the server
    const value = typeof text === "string" ? qx.bom.String.escape(text) : text;
    const label = new qx.ui.basic.Label(value).set({ rich: true, wrap: true, alignY: "middle" });
    this.add(label, { row: this.#row, column: 0 });
  }

  /**
   * @template {qx.ui.core.Widget} W
   * @param {string} id
   * @param {W} widget
   * @returns {W}
   */
  #name(id, widget) {
    this.addOwnedQxObject(widget, id);
    this.#named.push(widget);
    return widget;
  }
}
