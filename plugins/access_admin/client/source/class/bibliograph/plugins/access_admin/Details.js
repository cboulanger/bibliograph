/**
 * The fields of an entry, in two columns. Each widget has an object ID below this one.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.access_admin.Details" })
class Details extends qx.ui.container.Composite {
  #row = 0;

  /** @type {qx.ui.core.Widget[]} */
  #named = [];

  constructor() {
    super(new qx.ui.layout.Grid(10, 6));
    this.getLayout().setColumnFlex(1, 1);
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
    this.add(new qx.ui.basic.Label(label).set({ alignY: "middle" }), { row: this.#row, column: 0 });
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
   * @param {string} text plain text. Nothing is added if it is empty
   * @param {number} [column] 1 to place it below the fields
   */
  addText(text, column = 0) {
    if (String(text)) {
      const label = new qx.ui.basic.Label(qx.bom.String.escape(String(text))).set({ rich: true, wrap: true, selectable: true });
      this.add(label, { row: this.#row++, column, colSpan: 2 - column });
    }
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
      this.add(new qx.ui.basic.Label(label).set({ alignY: "middle" }), { row: this.#row, column: 0 });
    }
    this.add(row, { row: this.#row++, column: label ? 1 : 0, colSpan: label ? 1 : 2 });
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
