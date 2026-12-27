/**
 * The window in which users enter a text or choose a PDF, and check the references that were found. Object IDs: `text`,
 * `choose`, `file`, `pages`, `read`, `message`, `table` and `import`.
 *
 * @typedef {{type: string, fields: Record<string, string>, creators: Array<{family: string, given: string|null}>}} Reference
 */
@qx.decorator.Class()
class Window extends bibliograph.Window {
  /** Longer lists of names are cut */
  static SHOWN_NAMES = 3;

  /** @type {File|null} */
  #file = null;

  /** @type {Reference[]} */
  #items = [];

  /**
   * @param {{read: qx.ui.command.Command, add: qx.ui.command.Command}} commands
   */
  constructor(commands) {
    super(qx.locale.Manager.tr("References from text or a PDF"));
    this.set({ layout: new qx.ui.layout.VBox(8), width: 850, height: 640, showMinimize: false, contentPadding: 10 });
    this.addListenerOnce("appear", () => this.center());
    this.getQxObject("read").setCommand(commands.read);
    this.getQxObject("import").setCommand(commands.add);

    this.add(this.getQxObject("text"), { flex: 1 });
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(5).set({ alignY: "middle" }));
    row.add(this.getQxObject("choose"));
    row.add(this.getQxObject("file"), { flex: 1 });
    this.pagesLabel = new qx.ui.basic.Label(this.tr("Pages")).set({ visibility: "excluded" });
    row.add(this.pagesLabel);
    row.add(this.getQxObject("pages"));
    row.add(this.getQxObject("read"));
    this.add(row);
    this.add(this.getQxObject("message"));
    this.add(this.getQxObject("table"), { flex: 2 });
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    buttons.add(this.getQxObject("import"));
    this.add(buttons);
  }

  /** @returns {qx.ui.form.TextArea} */
  @qx.decorator.Object()
  text() {
    return new qx.ui.form.TextArea().set({
      placeholder: this.tr("Paste a bibliography or footnotes here, or choose a PDF"),
      minHeight: 150
    });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("choose")
  chooseButton() {
    const button = new qx.ui.form.Button(this.tr("Choose PDF …"));
    button.addListener("execute", () => (this.#file ? this.#setFile(null) : this.#chooseFile()));
    return button;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  file() {
    return new qx.ui.basic.Label();
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.decorator.Object()
  pages() {
    return new qx.ui.form.TextField().set({ width: 90, placeholder: this.tr("all"), visibility: "excluded" });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("read")
  readButton() {
    return new qx.ui.form.Button();
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label(
      this.tr("The text is sent to the provider of your language model. Nothing is stored until you add the references.")
    ).set({ rich: true, wrap: true });
  }

  /** @returns {qx.ui.table.Table} */
  @qx.decorator.Object()
  table() {
    const model = new qx.ui.table.model.Simple();
    model.setColumns(
      [this.tr("Persons"), this.tr("Title"), this.tr("Year"), this.tr("Published in"), this.tr("Type")].map(String),
      ["creators", "title", "year", "publication", "type"]
    );
    // The order is that of the text, so that it can be compared
    [0, 1, 2, 3, 4].forEach(column => model.setColumnSortable(column, false));
    const table = new qx.ui.table.Table(model, {
      tableColumnModel: owner => new qx.ui.table.columnmodel.Resize(owner)
    }).set({ showCellFocusIndicator: false, statusBarVisible: false });
    const behavior = table.getTableColumnModel().getBehavior();
    ["2*", "4*", 80, "2*", 130].forEach((width, column) => behavior.setWidth(column, width));
    table.getSelectionModel().setSelectionMode(qx.ui.table.selection.Model.MULTIPLE_INTERVAL_SELECTION_TOGGLE);
    return table;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("import")
  importButton() {
    return new qx.ui.form.Button();
  }

  /** @returns {{text: string}|{file: File, pages: string}|null} what the user has entered, or null if there is nothing */
  getInput() {
    if (this.#file) {
      return { file: this.#file, pages: this.getQxObject("pages").getValue() ?? "" };
    }
    const text = this.getQxObject("text").getValue() ?? "";
    return text.trim() ? { text } : null;
  }

  /**
   * @param {string} text
   */
  showMessage(text) {
    this.getQxObject("message").setValue(qx.bom.String.escape(text));
  }

  /**
   * Shows references. All are selected at first
   *
   * @param {Reference[]} items
   * @param {(type: string) => string} getLabel name of a type of items
   */
  showItems(items, getLabel) {
    this.#items = items;
    const rows = items.map(({ type, fields, creators }) => {
      const names = (creators ?? []).map(({ family, given }) => (given ? `${family}, ${given}` : family));
      const more = names.length > Window.SHOWN_NAMES ? " …" : "";
      return {
        creators: names.slice(0, Window.SHOWN_NAMES).join("; ") + more,
        title: fields.title,
        year: fields.date ?? "",
        publication: fields.publicationTitle ?? "",
        type: getLabel(type)
      };
    });
    const table = this.getQxObject("table");
    table.getSelectionModel().resetSelection();
    table.getTableModel().setDataAsMapArray(rows, true, false);
    if (rows.length) {
      table.getSelectionModel().setSelectionInterval(0, rows.length - 1);
    }
  }

  /** @returns {Reference[]} */
  getSelectedItems() {
    const selected = [];
    this.getQxObject("table").getSelectionModel().iterateSelection(row => selected.push(this.#items[row]));
    return selected.filter(Boolean);
  }

  /** Lets the user choose a file */
  #chooseFile() {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = ".pdf,application/pdf";
    input.addEventListener("change", () => input.files[0] && !this.isDisposed() && this.#setFile(input.files[0]));
    input.click();
  }

  /**
   * @param {File|null} file null: the text counts again
   */
  #setFile(file) {
    this.#file = file;
    this.getQxObject("file").setValue(file?.name ?? "");
    this.getQxObject("choose").setLabel(file ? this.tr("Remove PDF") : this.tr("Choose PDF …"));
    this.getQxObject("text").setEnabled(!file);
    [this.pagesLabel, this.getQxObject("pages")].forEach(widget => widget.setVisibility(file ? "visible" : "excluded"));
  }
}
