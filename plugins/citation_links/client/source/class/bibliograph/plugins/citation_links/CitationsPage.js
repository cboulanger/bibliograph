/**
 * A page of the editor with a list of publications: what the item cites, or what cites it. Rows are loaded while the user
 * scrolls, because there can be many hundreds.
 *
 * Object IDs: the buttons of other plugins, `search`, `message` and `table`.
 *
 * @typedef {{state: "known"|"trashed"|"missing"|"hidden", library: string, library_name: string, key: string, creators: string,
 *   year: string, title: string, label: string}} Target
 * @typedef {{target: Target|null, address: string, predicates: string[]}} Publication
 * @typedef {{total: number, items: Publication[], labels: Record<string, Record<string, string>>}} Rows
 */
@qx.decorator.Class({ events: { open: "qx.event.type.Data" }, include: [qx.locale.MTranslation] })
class CitationsPage extends qx.ui.container.Composite {
  /** The IDs of the columns by which the server can sort */
  static SORTED = ["creators", "year", "title", "library_name"];

  /** Original widths of the columns */
  static WIDTHS = ["2*", 60, "4*", 130, 130];

  #buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));

  #find;
  #report;
  #empty;

  /** Whether the list belongs to an item */
  #isReady = false;

  /**
   * @param {object} options
   * @param {string} options.empty what the page says if there are no citations
   * @param {(page: Record<string, unknown>, options: {signal: AbortSignal}) => Promise<Rows>} options.find loads rows. The page
   *   has the entries `search`, `sort`, `descending`, `offset` and `limit`
   * @param {(error: Error) => void} options.report
   */
  constructor({ empty, find, report }) {
    super(new qx.ui.layout.VBox());
    this.#empty = empty;
    this.#find = find;
    this.#report = report;
    const bar = new qx.ui.container.Composite(new qx.ui.layout.HBox(8).set({ alignY: "middle" })).set({ padding: [6, 10] });
    bar.add(this.#buttons);
    bar.add(new qx.ui.core.Spacer(), { flex: 1 });
    bar.add(this.getQxObject("search"));
    this.add(bar);
    this.add(this.getQxObject("message"));
    this.add(this.getQxObject("table"), { flex: 1 });
  }

  /** @returns {qx.ui.container.Composite} for buttons of other plugins */
  getButtons() {
    return this.#buttons;
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.decorator.Object()
  search() {
    const field = new qx.ui.form.TextField().set({ width: 200, placeholder: this.tr("Search"), liveUpdate: true });
    field.addListener("changeValue", () => this.#reloadSoon());
    return field;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label().set({ rich: true, padding: 10, textColor: "text-muted", visibility: "excluded" });
  }

  /** @returns {qx.ui.table.Table} */
  @qx.decorator.Object()
  table() {
    const { TableModel, LinkCell } = bibliograph.plugins.references;
    const labels = [this.tr("Persons"), this.tr("Year"), this.tr("Title"), this.tr("Library"), this.tr("Kind")].map(String);
    const model = new TableModel({
      columns: Object.fromEntries([...CitationsPage.SORTED, "kind"].map((id, index) => [id, labels[index]])),
      find: (page, options) => this.#load(page, options),
      report: error => this.#report(error)
    });
    model.setColumnSortable(4, false);
    const table = new qx.ui.table.Table(model, {
      tableColumnModel: owner => new qx.ui.table.columnmodel.Resize(owner)
    }).set({ showCellFocusIndicator: false, statusBarVisible: false, decorator: null });
    const columns = table.getTableColumnModel();
    CitationsPage.WIDTHS.forEach((width, column) => columns.getBehavior().setWidth(column, width));
    columns.setDataCellRenderer(2, new LinkCell(row => Boolean(model.getRowData(row)?.link)));
    table.addListener("cellTap", event => {
      const link = event.getColumn() === 2 ? model.getRowData(event.getRow())?.link : null;
      if (link) {
        this.fireDataEvent("open", link);
      }
    });
    return table;
  }

  /**
   * Loads the list again.
   *
   * @param {boolean} isReady false if there is no item
   * @param {boolean} [isOther] whether it is another item, for which the search is not meant
   */
  reload(isReady, isOther = false) {
    this.#isReady = isReady;
    if (isOther) {
      this.getQxObject("search").resetValue();
      this.getQxObject("table").getSelectionModel().resetSelection();
      this.getQxObject("table").scrollCellVisible(0, 0);
    }
    this.getQxObject("table").getTableModel().reloadData();
  }

  /** Waits until the user has stopped typing */
  #reloadSoon() {
    window.clearTimeout(this.#timer);
    this.#timer = window.setTimeout(() => !this.isDisposed() && this.reload(this.#isReady), 250);
  }

  /** @type {number|undefined} */
  #timer;

  /**
   * @param {Record<string, unknown>} page
   * @param {{signal: AbortSignal}} options
   * @returns {Promise<{total: number, items: Array<Record<string, unknown>>}>} rows of the table
   */
  async #load(page, options) {
    if (!this.#isReady) {
      return { total: 0, items: [] };
    }
    const search = (this.getQxObject("search").getValue() ?? "").trim();
    const { total, items, labels } = await this.#find({ ...page, search }, options);
    if (!options.signal.aborted) {
      const text = total ? "" : search ? this.tr("Nothing found") : this.#empty;
      this.getQxObject("message").set({ value: qx.bom.String.escape(String(text)), visibility: total ? "excluded" : "visible" });
      this.getQxObject("table").setVisibility(total ? "visible" : "hidden");
    }
    return { total, items: items.map(item => this.#row(item, labels)) };
  }

  /**
   * @param {Publication} publication
   * @param {Record<string, Record<string, string>>} labels
   * @returns {Record<string, unknown>}
   */
  #row({ target, address, predicates }, labels) {
    const language = qx.locale.Manager.getInstance().getLanguage();
    const kind = predicates.map(iri => labels[iri]?.[language] ?? labels[iri]?.en ?? iri).join(", ");
    if (!target) {
      // Addresses can come from imported files, so nothing but web addresses may be opened
      const link = /^https?:\/\//.test(address) ? { address } : null;
      return { creators: "", year: "", title: address, library_name: this.tr("Not in a library").toString(), kind, link };
    }
    const { state, creators, year, key, library } = target;
    const problem = { missing: this.tr("Deleted item"), hidden: this.tr("Item in a library that you cannot open") }[state];
    const place = [target.library_name || this.tr("This library"), state === "trashed" && this.tr("in the trash")];
    return {
      creators,
      year,
      title: String(problem ?? (target.title || key)),
      library_name: state === "hidden" ? "" : place.filter(Boolean).join(", "),
      kind,
      link: problem ? null : { library, key }
    };
  }

  destruct() {
    window.clearTimeout(this.#timer);
  }
}
