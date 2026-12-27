/**
 * The window with queries. Object IDs: `examples`, with an entry for each ready-made query, `libraries`, with an entry for each
 * library, `text`, `run`, `save`, `message`, `table` and `turtle`. One of the last two shows the results.
 *
 * Events:
 *
 * - `example`: the user wants the ready-made query with the ID in the data
 * - `run`: the user wants an answer to the query, with `{libraries, text}`
 * - `openItem`: the user has clicked an item, `{library, key}`
 * - `openEntry`: the user has clicked a person or the like, `{pids, libraries}` with its identifiers and what was searched
 * - `openPage`: the user has clicked any other address
 * - `save`: the user wants a file, `{name, type, text}`
 *
 * @typedef {{text: string, label: string, address: string, pids: string[], library: string, key: string}} Cell
 * @typedef {{columns: string[], rows: Cell[][], turtle: string|null, cut: boolean}} Results
 */
@qx.decorator.Class({
  events: {
    example: "qx.event.type.Data",
    run: "qx.event.type.Data",
    openItem: "qx.event.type.Data",
    openEntry: "qx.event.type.Data",
    openPage: "qx.event.type.Data",
    save: "qx.event.type.Data"
  }
})
class QueryWindow extends bibliograph.Window {
  /** @type {Results|null} */
  #results = null;

  /** @type {Set<string>} IDs of the libraries to search */
  #chosen = new Set();

  /** @type {string[]} the libraries of the last query */
  #searched = [];

  /** @type {string|null} the library that was open before */
  #openLibrary = null;

  constructor() {
    super(qx.locale.Manager.tr("Query the graph"));
    this.set({
      layout: new qx.ui.layout.VBox(8),
      width: 850,
      height: 620,
      showMinimize: false,
      contentPadding: 10
    });
    this.addListenerOnce("appear", () => this.center());
    const head = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    ["examples", "libraries"].forEach(id => head.add(this.getQxObject(id)));
    this.add(head);
    const pane = new qx.ui.splitpane.Pane("vertical").set({ decorator: null });
    pane.add(this.getQxObject("text"), 1);
    this.lower = new qx.ui.container.Composite(new qx.ui.layout.VBox(8));
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(8).set({ alignY: "middle" }));
    buttons.add(this.getQxObject("run"));
    buttons.add(this.getQxObject("message"), { flex: 1 });
    buttons.add(this.getQxObject("save"));
    this.lower.add(buttons);
    this.lower.add(this.getQxObject("turtle"), { flex: 1 });
    pane.add(this.lower, 2);
    this.add(pane, { flex: 1 });
  }

  /** @returns {qx.ui.form.MenuButton} */
  @qx.decorator.Object()
  examples() {
    const menu = new qx.ui.menu.Menu();
    const button = new qx.ui.form.MenuButton(this.tr("Ready-made queries"), null, menu);
    bibliograph.plugins.graph.Examples.list().forEach(({ id, label }) => {
      const entry = new qx.ui.menu.Button(label);
      entry.addListener("execute", () => this.fireDataEvent("example", id));
      menu.add(entry);
      button.addOwnedQxObject(entry, id);
    });
    return button;
  }

  /** @returns {qx.ui.form.MenuButton} */
  @qx.decorator.Object()
  libraries() {
    return new qx.ui.form.MenuButton("", "@BootstrapIcons/book/16", new qx.ui.menu.Menu());
  }

  /** @returns {qx.ui.form.TextArea} */
  @qx.decorator.Object()
  text() {
    const area = new qx.ui.form.TextArea().set({
      font: "monospace",
      wrap: false,
      minHeight: 80,
      placeholder: this.tr("A query in the language SPARQL. Choose a ready-made one to begin with.")
    });
    area.addListener("keydown", event => {
      if (event.getKeyIdentifier() === "Enter" && event.isCtrlOrCommandPressed()) {
        event.preventDefault();
        this.#run();
      }
    });
    return area;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  run() {
    const button = new qx.ui.form.Button(this.tr("Run"), "@BootstrapIcons/play-fill/16").set({
      appearance: "primary-button",
      toolTipText: this.tr("Ctrl+Enter")
    });
    button.addListener("execute", () => this.#run());
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  save() {
    const button = new qx.ui.form.Button(this.tr("Save as file"), "@BootstrapIcons/download/16").set({ enabled: false });
    button.addListener("execute", () => this.fireDataEvent("save", QueryWindow.toFile(this.#results)));
    return button;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label("").set({ rich: true, wrap: true, selectable: true, allowGrowX: true });
  }

  /** @returns {qx.ui.form.TextArea} */
  @qx.decorator.Object()
  turtle() {
    return new qx.ui.form.TextArea().set({ font: "monospace", wrap: false, readOnly: true, visibility: "excluded" });
  }

  /**
   * Shows which libraries can be searched. The one that is open is chosen, unless the user has chosen others
   *
   * @param {Array<{id: string, name: string}>} libraries
   * @param {string|null} open
   */
  showLibraries(libraries, open) {
    const isUntouched = !this.#chosen.size || (this.#chosen.size === 1 && this.#chosen.has(this.#openLibrary));
    this.#openLibrary = open;
    const known = new Set(libraries.map(({ id }) => id));
    this.#chosen = new Set(isUntouched ? [open] : this.#chosen).intersection(known);
    const button = this.getQxObject("libraries");
    const menu = button.getMenu();
    menu.removeAll().forEach(entry => entry.destroy());
    libraries.forEach(({ id, name }) => {
      const entry = new qx.ui.menu.CheckBox(name).set({ value: this.#chosen.has(id) });
      entry.addListener("changeValue", event => {
        this.#chosen[event.getData() ? "add" : "delete"](id);
        this.#showChosen(libraries);
      });
      menu.add(entry);
      button.addOwnedQxObject(entry, id);
    });
    this.#showChosen(libraries);
  }

  /** Tells that the server is working */
  showWaiting() {
    this.getQxObject("run").setEnabled(false);
    this.#say(this.tr("Searching …"));
  }

  /**
   * @param {string} message
   */
  showError(message) {
    this.getQxObject("run").setEnabled(true);
    this.#say(message, true);
  }

  /**
   * @param {Results} results
   */
  showResults(results) {
    this.#results = results;
    this.getQxObject("run").setEnabled(true);
    this.getQxObject("save").setEnabled(true);
    const { columns, rows, turtle, cut } = results;
    const old = this.getQxObject("table");
    if (old) {
      this.removeOwnedQxObject(old);
      old.destroy();
    }
    this.getQxObject("turtle").set({ value: turtle ?? "", visibility: turtle === null ? "excluded" : "visible" });
    if (turtle === null) {
      const table = this.#createTable(columns, rows);
      this.lower.add(table, { flex: 1 });
      this.addOwnedQxObject(table, "table");
      const count = this.trn("%1 result", "%1 results", rows.length, rows.length);
      this.#say(cut ? this.tr("These are the first %1 results. There are more.", rows.length) : count);
    } else {
      this.#say(cut ? this.tr("These are not all triples. There are more.") : "");
    }
  }

  /**
   * The results as a file: CSV for a table, otherwise Turtle
   *
   * @param {Results} results
   * @returns {{name: string, type: string, text: string}}
   */
  static toFile({ columns, rows, turtle }) {
    if (turtle !== null) {
      return { name: "graph.ttl", type: "text/turtle", text: turtle };
    }
    const quote = text => (/[",\r\n]/.test(text) ? `"${text.replaceAll("\"", "\"\"")}"` : text);
    const lines = [columns, ...rows.map(row => row.map(({ text }) => text))];
    return { name: "graph.csv", type: "text/csv", text: lines.map(line => `${line.map(quote).join(",")}\r\n`).join("") };
  }

  /** Announces the query of the user */
  #run() {
    const text = this.getQxObject("text").getValue() ?? "";
    if (!this.getQxObject("run").getEnabled() || !text.trim()) {
      return;
    }
    if (!this.#chosen.size) {
      this.showError(this.tr("Choose a library."));
      return;
    }
    this.#searched = [...this.#chosen];
    this.fireDataEvent("run", { libraries: [...this.#chosen], text });
  }

  /**
   * @param {string} text
   * @param {boolean} [isError]
   */
  #say(text, isError = false) {
    this.getQxObject("message").set({
      value: qx.bom.String.escape(String(text)),
      textColor: isError ? "invalid" : "text-muted"
    });
  }

  /**
   * @param {Array<{id: string, name: string}>} libraries
   */
  #showChosen(libraries) {
    const names = libraries.filter(({ id }) => this.#chosen.has(id)).map(({ name }) => name);
    this.getQxObject("libraries").setLabel(
      names.length > 2 ? this.tr("%1 libraries", names.length) : names.join(", ") || this.tr("Choose a library")
    );
  }

  /**
   * @param {string[]} columns
   * @param {Cell[][]} rows
   * @returns {qx.ui.table.Table}
   */
  #createTable(columns, rows) {
    const model = new qx.ui.table.model.Simple();
    model.setColumns(columns, columns.map((_, number) => `column${number}`));
    // The query decides about the order
    columns.forEach((_, number) => model.setColumnSortable(number, false));
    model.setData(rows.map(row => row.map(({ label, text }) => label || text)));
    const table = new qx.ui.table.Table(model, {
      tableColumnModel: owner => new qx.ui.table.columnmodel.Resize(owner)
    }).set({ showCellFocusIndicator: false, statusBarVisible: false, columnVisibilityButtonVisible: false });
    const renderer = new bibliograph.plugins.graph.LinkCell((row, column) => Boolean(rows[row]?.[column]?.address));
    columns.forEach((_, number) => table.getTableColumnModel().setDataCellRenderer(number, renderer));
    table.addListener("cellTap", event => this.#follow(rows[event.getRow()]?.[event.getColumn()]));
    return table;
  }

  /**
   * @param {Cell|undefined} cell
   */
  #follow(cell) {
    if (!cell?.address) {
      return;
    }
    if (cell.key) {
      this.fireDataEvent("openItem", { library: cell.library, key: cell.key });
    } else if (cell.pids.length) {
      this.fireDataEvent("openEntry", { pids: cell.pids, libraries: this.#searched });
    } else {
      this.fireDataEvent("openPage", cell.address);
    }
  }
}
