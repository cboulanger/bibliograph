/**
 * The page with what all users have used. Object IDs: `period` and `table`.
 */
@qx.decorator.Class()
class Usage extends qx.ui.tabview.Page {
  /**
   * @param {() => void} changed called when the user chooses another period
   */
  constructor(changed) {
    super(qx.locale.Manager.tr("Usage"));
    this.setLayout(new qx.ui.layout.VBox(8));
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    row.add(this.getQxObject("period"));
    this.add(row);
    this.add(this.getQxObject("table"), { flex: 1 });
    this.getQxObject("period").addListener("changeSelection", () => changed());
  }

  /** @returns {qx.ui.form.SelectBox} */
  @qx.decorator.Object()
  period() {
    const box = new qx.ui.form.SelectBox().set({ width: 180 });
    const periods = [[30, this.tr("Last 30 days")], [365, this.tr("Last year")], [730, this.tr("Last two years")]];
    periods.forEach(([days, label]) => box.add(new qx.ui.form.ListItem(label, null, days)));
    return box;
  }

  /** @returns {qx.ui.table.Table} */
  @qx.decorator.Object()
  table() {
    const model = new qx.ui.table.model.Simple();
    model.setColumns(
      [this.tr("User"), this.tr("Provider"), this.tr("Model"), this.tr("Requests"), this.tr("Failed"), this.tr("Tokens sent"), this.tr("Tokens received"), this.tr("Own key")].map(String),
      ["user", "provider", "model", "calls", "failed", "input_tokens", "output_tokens", "own"]
    );
    const table = new qx.ui.table.Table(model, {
      tableColumnModel: owner => new qx.ui.table.columnmodel.Resize(owner)
    }).set({ showCellFocusIndicator: false, statusBarVisible: false });
    const behavior = table.getTableColumnModel().getBehavior();
    ["2*", "2*", "3*", 80, 80, 110, 120, 80].forEach((width, column) => behavior.setWidth(column, width));
    return table;
  }

  /** @returns {number} days */
  getDays() {
    return this.getQxObject("period").getSelection()[0].getModel();
  }

  /**
   * @param {Array<{own_key: boolean}>} rows
   */
  showRows(rows) {
    const own = row => ({ ...row, own: row.own_key ? this.tr("yes").toString() : "" });
    this.getQxObject("table").getTableModel().setDataAsMapArray(rows.map(own), true, false);
  }
}
