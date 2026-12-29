/**
 * Compares items: a column for each of them, and a line for each part in which they differ. The user can choose a value in each line.
 *
 * The table creates {@link bibliograph.plugins.references.ComparedValue}s, and its owner gives them object IDs and decides what a
 * click means. The rows come from the server, see `ComparedRow` in the plugin API.
 *
 * @typedef {{text: string, labels: Record<string, string>, persons: bibliograph.plugins.references.ComparedValue.Name[],
 *   entity: string, pids: string[], can_choose: boolean}} Value
 * @typedef {{name: string, labels: Record<string, string>, values: Value[]}} Row
 */
@qx.define.Class({ include: [qx.locale.MTranslation] })
class ComparisonTable extends qx.ui.container.Composite {
  /** @type {bibliograph.plugins.references.ComparedValue.AuthorityFile[]} */
  #files = [];

  #count = 0;

  /**
   * Starts again.
   *
   * @param {qx.ui.core.Widget[]} headings one for each item, and maybe another one for remarks
   * @param {bibliograph.plugins.references.ComparedValue.AuthorityFile[]} [files] to name the links
   */
  showHeadings(headings, files = []) {
    this.removeAll().forEach(widget => widget.destroy());
    this.#files = files;
    this.#count = 1;
    const layout = new qx.ui.layout.Grid(0, 0);
    layout.setColumnMaxWidth(0, 150);
    headings.forEach((heading, index) => {
      layout.setColumnFlex(index + 1, 1);
      layout.setColumnMinWidth(index + 1, 150);
    });
    this.setLayout(layout);
    [new qx.ui.core.Spacer(), ...headings].forEach((widget, column) => this.#addCell(widget, 0, column, "background-header"));
  }

  /**
   * @param {Row} row
   * @param {qx.ui.core.Widget} [remark] for the last column
   * @returns {Array<bibliograph.plugins.references.ComparedValue|null>} null: this item cannot have a value here
   */
  addRow(row, remark) {
    const number = this.#count++;
    const label = this.labelOf(row);
    this.#addCell(new qx.ui.basic.Label(qx.bom.String.escape(label)).set({ rich: true, wrap: true, textColor: "text-muted", padding: [8, 11] }), number, 0);
    const cells = row.values.map((value, index) => {
      const cell = value.can_choose ? new bibliograph.plugins.references.ComparedValue(this.#namesOf(value), label, this.#files) : null;
      this.#addCell(cell ?? new qx.ui.core.Spacer(), number, index + 1);
      return cell;
    });
    if (remark) {
      this.#addCell(remark, number, cells.length + 1);
    }
    return cells;
  }

  /**
   * @param {{name: string, labels: Record<string, string>}} part a row, or something else that names a part of items
   * @returns {string}
   */
  labelOf({ name, labels }) {
    const known = { type: this.tr("Type"), creators: this.tr("Persons") };
    return (known[name] ?? bibliograph.api.localize(labels)).toString();
  }

  /**
   * @param {Value} value
   * @returns {bibliograph.plugins.references.ComparedValue.Name[]}
   */
  #namesOf({ text, labels, persons, entity, pids }) {
    if (persons.length) {
      return persons;
    }
    const name = bibliograph.api.localize(labels) || text;
    return name ? [{ name, entity, pids }] : [];
  }

  /**
   * @param {qx.ui.core.LayoutItem} widget
   * @param {number} row
   * @param {number} column
   * @param {string|null} [color]
   */
  #addCell(widget, row, column, color = null) {
    const cell = new qx.ui.container.Composite(new qx.ui.layout.VBox()).set({ decorator: "border-bottom", backgroundColor: color });
    cell.add(widget, { flex: 1 });
    this.add(cell, { row, column });
  }
}
