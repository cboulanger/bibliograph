/**
 * The results from all libraries. The event `openResult` has the row that the user has clicked twice.
 *
 * Object IDs: `summary` and `table`.
 */
@qx.decorator.Class({
  events: { openResult: "qx.event.type.Data" },
  include: [qx.locale.MTranslation]
})
class ResultsWindow extends bibliograph.Window {
  /** Original widths of the columns */
  static WIDTHS = ["1*", "2*", "3*", 60, "2*"];

  constructor() {
    super();
    this.set({
      caption: this.tr("All libraries"),
      layout: new qx.ui.layout.VBox(5),
      width: 800,
      height: 450,
      showMinimize: false,
      contentPadding: 0
    });
    this.add(this.getQxObject("summary"));
    this.add(this.getQxObject("table"), { flex: 1 });
    this.addListenerOnce("appear", () => this.center());
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  summary() {
    return new qx.ui.basic.Label().set({ rich: true, padding: 5 });
  }

  /** @returns {qx.ui.table.Table} */
  @qx.decorator.Object()
  table() {
    const model = new qx.ui.table.model.Simple();
    model.setColumns(
      [this.tr("Library"), this.tr("Persons"), this.tr("Title"), this.tr("Year"), this.tr("Published in")].map(String),
      ["library", "creators", "title", "year", "publication"]
    );
    const table = new qx.ui.table.Table(model, {
      tableColumnModel: owner => new qx.ui.table.columnmodel.Resize(owner)
    }).set({ showCellFocusIndicator: false, statusBarVisible: false, decorator: null });
    const behavior = table.getTableColumnModel().getBehavior();
    ResultsWindow.WIDTHS.forEach((width, column) => behavior.setWidth(column, width));
    table.addListener("cellDbltap", event => this.fireDataEvent("openResult", model.getRowDataAsMap(event.getRow())));
    return table;
  }

  /**
   * @param {Array<Record<string, string>>} rows
   * @param {Array<qx.locale.LocalizedString|string>} lines how much was found, and problems
   */
  showResults(rows, lines) {
    this.getQxObject("table").getTableModel().setDataAsMapArray(rows, true);
    this.getQxObject("summary").setValue(lines.map(line => qx.bom.String.escape(String(line))).join("<br>"));
  }
}
