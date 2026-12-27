/**
 * The window in which users ask a service for citations, and choose which of them become relations. Object IDs: `source`,
 * `find`, `subject`, `message`, `table` and `add`.
 *
 * @typedef {{key: string, label: string, addresses: string[]}} Publication
 * @typedef {{citing: Publication, cited: Publication, source: string}} Link
 */
@qx.decorator.Class()
class Window extends bibliograph.Window {
  /** Original widths of the columns */
  static WIDTHS = ["4*", 80, "4*", 110];

  /** @type {Link[]} */
  #links = [];

  /**
   * @param {{find: qx.ui.command.Command, add: qx.ui.command.Command}} commands
   */
  constructor(commands) {
    super(qx.locale.Manager.tr("Citation data"));
    this.set({ layout: new qx.ui.layout.VBox(8), width: 900, height: 560, showMinimize: false, contentPadding: 10 });
    this.addListenerOnce("appear", () => this.center());
    this.getQxObject("find").setCommand(commands.find);
    this.getQxObject("add").setCommand(commands.add);

    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(8).set({ alignY: "middle" }));
    row.add(this.getQxObject("subject"), { flex: 1 });
    row.add(this.getQxObject("source"));
    row.add(this.getQxObject("find"));
    this.add(row);
    this.add(this.getQxObject("message"));
    this.add(this.getQxObject("table"), { flex: 1 });
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    buttons.add(this.getQxObject("add"));
    this.add(buttons);
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  subject() {
    return new qx.ui.basic.Label().set({ font: "bold" });
  }

  /** @returns {qx.ui.form.SelectBox} */
  @qx.decorator.Object()
  source() {
    return new qx.ui.form.SelectBox().set({ width: 180 });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("find")
  findButton() {
    return new qx.ui.form.Button();
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label(
      this.tr("Finds out what the selected items cite, and what cites them. Nothing is stored until you add the relations.")
    ).set({ rich: true, wrap: true });
  }

  /** @returns {qx.ui.table.Table} */
  @qx.decorator.Object()
  table() {
    const model = new qx.ui.table.model.Simple();
    model.setColumns(
      [this.tr("Publication"), "", this.tr("Cited publication"), this.tr("In the library")].map(String),
      ["citing", "relation", "cited", "place"]
    );
    // The rows have to stay in the order of the links
    [0, 1, 2, 3].forEach(column => model.setColumnSortable(column, false));
    const table = new qx.ui.table.Table(model, {
      tableColumnModel: owner => new qx.ui.table.columnmodel.Resize(owner)
    }).set({ showCellFocusIndicator: false, statusBarVisible: false });
    const behavior = table.getTableColumnModel().getBehavior();
    Window.WIDTHS.forEach((width, column) => behavior.setWidth(column, width));
    table.getSelectionModel().setSelectionMode(qx.ui.table.selection.Model.MULTIPLE_INTERVAL_SELECTION_TOGGLE);
    return table;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("add")
  addButton() {
    return new qx.ui.form.Button();
  }

  /**
   * @param {Array<{id: string, label: string}>} sources
   */
  showSources(sources) {
    const box = this.getQxObject("source");
    box.removeAll().forEach(item => item.destroy());
    sources.forEach(({ id, label }) => box.add(new qx.ui.form.ListItem(label, null, id)));
  }

  /** @returns {string|null} ID of the chosen service */
  getSource() {
    return this.getQxObject("source").getSelection()[0]?.getModel() ?? null;
  }

  /**
   * @param {string} text
   */
  showMessage(text) {
    this.getQxObject("message").setValue(qx.bom.String.escape(text));
  }

  /**
   * Shows citations. Those between two items of the library are selected at first. The server lists them before the others
   *
   * @param {Link[]} links
   */
  showLinks(links) {
    this.#links = links;
    const rows = links.map(({ citing, cited }) => ({
      citing: citing.label,
      relation: this.tr("cites").toString(),
      cited: cited.label,
      place: (cited.key ? this.tr("both") : this.tr("only the first")).toString()
    }));
    const table = this.getQxObject("table");
    table.getSelectionModel().resetSelection();
    table.getTableModel().setDataAsMapArray(rows, true, false);
    const own = links.filter(({ cited }) => cited.key).length;
    if (own) {
      table.getSelectionModel().setSelectionInterval(0, own - 1);
    }
  }

  /** @returns {Link[]} */
  getSelectedLinks() {
    const selected = [];
    this.getQxObject("table").getSelectionModel().iterateSelection(row => selected.push(this.#links[row]));
    return selected.filter(Boolean);
  }
}
