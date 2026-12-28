/**
 * A page of the editor with a list of publications: what the item cites, or what cites it. Rows are loaded while the user
 * scrolls, because there can be many hundreds. If it has references that were found in PDFs, there are filters, and the user can
 * tick them.
 *
 * Object IDs: what other plugins contribute, `search`, `message`, `table` and `filters`, and in this `all`, `linked`, `present`,
 * `missing`, `suggested` and `tickAll`.
 *
 * @typedef {{state: "known"|"trashed"|"missing"|"hidden", library: string, library_name: string, key: string, creators: string,
 *   year: string, title: string, label: string}} Target
 * @typedef {{id: number, state: "linked"|"known"|"similar"|"unknown", key: string, creators: string, year: string, title: string,
 *   text: string, places: string[], service: string, found: string, record: ""|"found"|"suggested"|"missing"|"unsearchable",
 *   database: string, record_page: string}} Reference
 * @typedef {{target: Target|null, address: string, predicates: string[], reference: Reference|null}} Publication
 * @typedef {{total: number, items: Publication[], labels: Record<string, Record<string, string>>,
 *   states: Record<string, number>, records: Record<string, number>, known: number[], unknown: number[]}} Rows
 */
@qx.decorator.Class({
  events: {
    open: "qx.event.type.Data",

    /** The IDs of the ticked references */
    tick: "qx.event.type.Data",

    /** The reference in the selected row, or null */
    inspect: "qx.event.type.Data"
  },
  include: [qx.locale.MTranslation]
})
class CitationsPage extends qx.ui.container.Composite {
  /** The IDs of the columns with their widths. Except for `tick` and `kind`, the server can sort by them */
  static WIDTHS = {
    tick: 36,
    creators: "2*",
    year: 60,
    title: "4*",
    library_name: 130,
    kind: 130,
    places: 70,
    state: 150,
    record: 120
  };

  /** Columns that are visible only in lists without references, and only in those with them */
  static VISIBLE = { plain: ["library_name", "kind"], references: ["tick", "places", "state"] };

  /** The filters by the states that they let through */
  static FILTERS = {
    all: {},
    linked: { states: ["linked"] },
    present: { states: ["known", "similar"] },
    missing: { states: ["unknown"] },
    suggested: { records: ["suggested"] }
  };

  #buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
  #details = new qx.ui.container.Composite(new qx.ui.layout.Grow()).set({ width: 300, visibility: "excluded" });
  #actions = new qx.ui.container.Composite(new qx.ui.layout.VBox()).set({ visibility: "excluded" });

  /** @type {Set<number>} IDs of the ticked references */
  #ticked = new Set();

  /** @type {Set<number>} references that were ticked by this class once, so that the user's choice stays */
  #offered = new Set();

  /** @type {number[]} those that the present search and filter find and that can be ticked */
  #tickable = [];

  /** @type {string} what the last event `inspect` was about */
  #inspected = "null";

  #isEditable = false;
  #hasReferences = false;

  /** Whether databases were asked for the references */
  #hasRecords = false;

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
    this.add(this.getQxObject("filters"));
    this.add(this.getQxObject("message"));
    const body = new qx.ui.container.Composite(new qx.ui.layout.HBox());
    body.add(this.getQxObject("table"), { flex: 1 });
    body.add(this.#details);
    this.add(body, { flex: 1 });
    this.add(this.#actions);
    this.#showColumns();
  }

  /** @returns {qx.ui.container.Composite} for buttons of other plugins */
  getButtons() {
    return this.#buttons;
  }

  /** @returns {qx.ui.container.Composite} for what other plugins show about the selected reference */
  getDetails() {
    return this.#details;
  }

  /** @returns {qx.ui.container.Composite} for what other plugins do with the ticked references */
  getActions() {
    return this.#actions;
  }

  /**
   * @param {boolean} isEditable whether the user can change the item
   */
  setEditable(isEditable) {
    this.#isEditable = isEditable;
    this.#buttons.setVisibility(isEditable ? "visible" : "excluded");
    this.#showColumns();
  }

  /** @returns {qx.ui.container.Composite} */
  @qx.decorator.Object()
  filters() {
    const bar = new qx.ui.container.Composite(new qx.ui.layout.HBox(5).set({ alignY: "middle" }));
    bar.set({ padding: [0, 10, 6, 10], visibility: "excluded" });
    const all = new qx.ui.form.CheckBox(this.tr("Select all"));
    all.addListener("execute", () => this.#tickAll(all.getValue()));
    bar.addOwnedQxObject(all, "tickAll");
    bar.add(all, { flex: 1 });
    this.#group = new qx.ui.form.RadioGroup();
    for (const id of Object.keys(CitationsPage.FILTERS)) {
      const button = new qx.ui.form.ToggleButton();
      button.setUserData("filter", id);
      bar.addOwnedQxObject(button, id);
      bar.add(button);
      this.#group.add(button);
    }
    this.#group.addListener("changeSelection", () => this.reload(this.#isReady));
    return bar;
  }

  /** @type {qx.ui.form.RadioGroup} */
  #group;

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
    const labels = {
      tick: "",
      creators: this.tr("Persons"),
      year: this.tr("Year"),
      title: this.tr("Title"),
      library_name: this.tr("Library"),
      kind: this.tr("Kind"),
      places: this.tr("Place"),
      state: this.tr("State"),
      record: this.tr("Record")
    };
    const model = new TableModel({
      columns: Object.fromEntries(Object.entries(labels).map(([id, label]) => [id, String(label)])),
      find: (page, options) => this.#load(page, options),
      report: error => this.#report(error)
    });
    const ids = Object.keys(CitationsPage.WIDTHS);
    ["tick", "kind"].forEach(id => model.setColumnSortable(ids.indexOf(id), false));
    model.setSortColumnIndexWithoutSortingData(ids.indexOf("creators"));
    const table = new qx.ui.table.Table(model, {
      tableColumnModel: owner => new qx.ui.table.columnmodel.Resize(owner)
    }).set({ showCellFocusIndicator: false, statusBarVisible: false, columnVisibilityButtonVisible: false, decorator: null });
    const columns = table.getTableColumnModel();
    ids.forEach((id, column) => columns.getBehavior().setWidth(column, CitationsPage.WIDTHS[id]));
    columns.setDataCellRenderer(0, new bibliograph.plugins.citation_links.TickCell());
    const title = ids.indexOf("title");
    columns.setDataCellRenderer(title, new LinkCell(row => Boolean(model.getRowData(row)?.link)));
    table.getSelectionModel().addListener("changeSelection", () => this.#inspect());
    model.addListener("dataChanged", () => this.#inspect());
    table.addListener("keypress", event => {
      const row = model.getRowData(table.getFocusedRow());
      if (event.getKeyIdentifier() === "Space" && row) {
        this.#toggle(row);
        event.preventDefault();
      }
    });
    table.addListener("cellTap", event => {
      const row = model.getRowData(event.getRow());
      const link = event.getColumn() === title ? row?.link : null;
      if (row && event.getColumn() === 0) {
        this.#toggle(row);
      }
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
      this.#ticked.clear();
      this.#offered.clear();
      this.fireDataEvent("tick", []);
      this.#group.setSelection([this.#group.getSelectables()[0]]);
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
    const filter = this.#group.getSelection()[0].getUserData("filter");
    const found = await this.#find({ ...page, search, ...CitationsPage.FILTERS[filter] }, options);
    const { total, items, labels } = found;
    if (!options.signal.aborted) {
      this.#showFilters(found);
      const text = total ? "" : search || filter !== "all" ? this.tr("Nothing found") : this.#empty;
      this.getQxObject("message").set({ value: qx.bom.String.escape(String(text)), visibility: total ? "excluded" : "visible" });
      this.getQxObject("table").setVisibility(total ? "visible" : "hidden");
    }
    return { total, items: items.map(item => this.#row(item, labels)) };
  }

  /**
   * @param {Rows} found
   */
  #showFilters({ states, records, known, unknown }) {
    const numbers = Object.values(states);
    this.#hasReferences = numbers.length > 0;
    this.#hasRecords = ["found", "suggested", "missing"].some(state => records[state]);
    this.#tickable = [...known, ...unknown];
    // What the library has already only needs a relation, so most users will want it
    const fresh = known.filter(id => !this.#offered.has(id));
    if (fresh.length) {
      fresh.forEach(id => this.#offered.add(id) && this.#ticked.add(id));
      this.fireDataEvent("tick", [...this.#ticked]);
    }
    const count = id => CitationsPage.FILTERS[id].states.reduce((sum, state) => sum + (states[state] ?? 0), 0);
    const labels = {
      all: this.tr("All %1", numbers.reduce((sum, number) => sum + number, 0)),
      linked: this.tr("Linked %1", count("linked")),
      present: this.tr("In the library %1", count("present")),
      missing: this.tr("Not in the library %1", count("missing")),
      suggested: this.tr("Suggestions %1", records.suggested ?? 0)
    };
    this.#group.getSelectables().forEach(button => button.setLabel(labels[button.getUserData("filter")]));
    const suggested = this.getQxObject("filters").getQxObject("suggested");
    // It stays while it is in use, so that the user sees that everything is decided
    suggested.setVisibility(records.suggested || suggested.getValue() ? "visible" : "excluded");
    this.#showTickAll();
    this.#showColumns();
  }

  /** Shows what lists with references have in addition */
  #showColumns() {
    const columns = this.getQxObject("table").getTableColumnModel();
    const ids = Object.keys(CitationsPage.WIDTHS);
    const { plain, references } = CitationsPage.VISIBLE;
    const show = (id, isVisible) => {
      if (columns.isColumnVisible(ids.indexOf(id)) !== isVisible) {
        columns.setColumnVisible(ids.indexOf(id), isVisible);
      }
    };
    plain.forEach(id => show(id, !this.#hasReferences));
    references.forEach(id => show(id, this.#hasReferences && (id !== "tick" || this.#isEditable)));
    show("record", this.#hasRecords);
    this.getQxObject("filters").setVisibility(this.#hasReferences ? "visible" : "excluded");
    this.getQxObject("filters").getQxObject("tickAll").setVisibility(this.#isEditable ? "visible" : "hidden");
    const hasActions = this.#hasReferences && this.#isEditable && this.#actions.hasChildren();
    this.#actions.setVisibility(hasActions ? "visible" : "excluded");
  }

  /** Tells whether all references in the list are ticked */
  #showTickAll() {
    const all = this.getQxObject("filters").getQxObject("tickAll");
    all.setValue(this.#tickable.length > 0 && this.#tickable.every(id => this.#ticked.has(id)));
    all.setEnabled(this.#tickable.length > 0);
  }

  /**
   * @param {boolean} isTicked
   */
  #tickAll(isTicked) {
    this.#tickable.forEach(id => (isTicked ? this.#ticked.add(id) : this.#ticked.delete(id)));
    this.#showTicks();
  }

  /**
   * @param {Record<string, unknown>} row
   */
  #toggle({ tick, reference }) {
    if (typeof tick === "boolean" && this.#isEditable) {
      if (!this.#ticked.delete(reference.id)) {
        this.#ticked.add(reference.id);
      }
      this.#showTicks();
    }
  }

  /**
   * @param {number[]} ids of the references that shall be ticked, and no others
   */
  setTicked(ids) {
    if (ids.length !== this.#ticked.size || ids.some(id => !this.#ticked.has(id))) {
      this.#ticked = new Set(ids);
      this.#showTicks();
    }
  }

  /** Updates the loaded rows after a change of the ticks */
  #showTicks() {
    const table = this.getQxObject("table");
    for (const { row } of table.getTableModel().getLoadedRows()) {
      if (typeof row.tick === "boolean") {
        row.tick = this.#ticked.has(row.reference.id);
      }
    }
    table.updateContent();
    this.#showTickAll();
    this.fireDataEvent("tick", [...this.#ticked]);
  }

  /** Tells which reference is in the selected row */
  #inspect() {
    const table = this.getQxObject("table");
    const index = table.getSelectionModel().getAnchorSelectionIndex();
    const isSelected = table.getSelectionModel().isSelectedIndex(index);
    const row = isSelected ? table.getTableModel().getRowData(index) : null;
    if (isSelected && !row && index < table.getTableModel().getRowCount()) {
      return; // It is loaded again
    }
    const reference = row?.reference ?? null;
    const text = JSON.stringify(reference);
    if (text !== this.#inspected) {
      this.#inspected = text;
      this.#details.setVisibility(reference && this.#details.hasChildren() ? "visible" : "excluded");
      this.fireDataEvent("inspect", reference);
    }
  }

  /**
   * @param {Publication} publication
   * @param {Record<string, Record<string, string>>} labels
   * @returns {Record<string, unknown>}
   */
  #row(publication, labels) {
    const { reference, predicates, target } = publication;
    const state = predicates.length ? "linked" : reference?.state;
    const states = {
      linked: this.tr("Linked"),
      known: this.tr("In the library"),
      similar: this.tr("Perhaps in the library"),
      unknown: this.tr("Not in the library")
    };
    const records = {
      found: reference?.database,
      suggested: this.tr("Suggestion"),
      missing: this.tr("Not found"),
      unsearchable: this.tr("Not searched")
    };
    const isTickable = state === "known" || state === "unknown";
    return {
      ...(target || !reference ? this.#publicationCells(publication, labels) : CitationsPage.#referenceCells(reference)),
      tick: isTickable ? this.#ticked.has(reference.id) : undefined,
      places: reference?.places.join(", ") ?? "",
      state: String(states[state] ?? ""),
      record: String(records[reference?.record] ?? ""),
      reference: reference && { ...reference, state }
    };
  }

  /**
   * @param {Reference} reference a publication that is in no library
   * @returns {Record<string, unknown>}
   */
  static #referenceCells({ creators, year, title, text }) {
    return { creators, year, title: title || text, library_name: "", kind: "", link: null };
  }

  /**
   * @param {Publication} publication
   * @param {Record<string, Record<string, string>>} labels
   * @returns {Record<string, unknown>}
   */
  #publicationCells({ target, address, predicates }, labels) {
    const language = qx.locale.Manager.getInstance().getLanguage();
    const names = predicates.map(iri => labels[iri]?.[language] ?? labels[iri]?.en ?? iri);
    const kind = names.join(", ") || String(this.tr("Found in the PDF"));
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
    this.#group.dispose();
  }
}
