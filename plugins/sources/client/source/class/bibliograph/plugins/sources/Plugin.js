/**
 * The client side: a window to search in other services and to add what was found to the open library.
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.sources.api.state;

  /** So many results are fetched at once */
  static PAGE_SIZE = 25;

  /** Original widths of the columns */
  static WIDTHS = ["2*", "4*", 60, "2*", 130];

  // Interface

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.importMenu)
  importActions() {
    this.window = new bibliograph.Window(this.tr("Other services")).set({
      layout: new qx.ui.layout.VBox(5),
      width: 800,
      height: 500,
      showMinimize: false,
      contentPadding: 0
    });
    this.window.addListenerOnce("appear", () => this.window.center());
    this.context.onStop(() => this.window.destroy());
    this.window.add(this.#createSearch());
    this.summary = new qx.ui.basic.Label(
      this.tr("Enter words from the title, names, a DOI or an ISBN.")
    ).set({ rich: true, padding: 5 });
    this.window.add(this.summary);
    this.window.addOwnedQxObject(this.summary, "summary");
    this.window.add(this.#createTable(), { flex: 1 });
    this.window.add(this.#createButtons());
    const open = this.context.command({ label: this.tr("From catalogues and databases …"), execute: () => this.window.open() });
    const button = new qx.ui.menu.Button(null, null, open);
    button.addOwnedQxObject(this.window, "window");
    // A click on "Import" opens it
    return [{ id: "sources", widget: button, order: -20 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.table.Table, widths: Array<number|string>}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.preferences.api.points.layout)
  layout() {
    return [{ id: "sources.results", widget: this.table, widths: Plugin.WIDTHS }];
  }

  // State

  /**
   * @param {{user: Record<string, unknown>|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<Array<{id: string, label: string}>>|Array<never>}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.sources.api.state.sources, [bibliograph.api.state.user])
  loadSources({ user }, { signal }) {
    return user ? this.context.request("list_sources", {}, { signal }) : [];
  }

  /**
   * @param {{sources: Array<{id: string, label: string}>}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.sources.api.state.sources)
  showSources({ sources }) {
    this.sourceBox.removeAll().forEach(item => item.destroy());
    sources.forEach(({ id, label }) => this.sourceBox.add(new qx.ui.form.ListItem(label, null, id)));
  }

  /**
   * @param {{found: {total: number, items: Array<Record<string, unknown>>}|null, info: Record<string, unknown>|null}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.plugins.sources.api.state.found,
    bibliograph.plugins.references.api.state.info
  )
  showFound({ found, info }) {
    if (!found) {
      return;
    }
    const { items, total } = found;
    // Names of the types come with the open library
    const labels = info?.schema.labels[qx.locale.Manager.getInstance().getLanguage()] ?? info?.schema.labels.en;
    const rows = items.map(item => ({ ...item, type: labels?.types[item.item.type] ?? item.item.type }));
    this.model.setDataAsMapArray(rows, true, false);
    this.summary.setValue(
      total > items.length ?
        this.tr("%1 items were found. These are the first %2.", total, items.length) :
        this.tr("%1 items were found.", total)
    );
  }

  // Actions

  /**
   * @param {{source: string, text: string}} wanted
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.sources.api.actions.search)
  async search({ source, text }, { set }) {
    await this.#work(set, async () => {
      const { total, items } = await this.#fetch(source, text, 0);
      this.table.getSelectionModel().resetSelection();
      set({ found: { source, text, total, items }, selection: [] });
    });
  }

  /**
   * @param {Array<Record<string, unknown>>} items
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.plugins.sources.api.actions.select)
  select(items, { set }) {
    set({ selection: items });
  }

  /**
   * @param {undefined} _
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.sources.api.actions.more)
  async more(_, { set }) {
    const { source, text, items: known } = this.context.get(bibliograph.plugins.sources.api.state.found);
    await this.#work(set, async () => {
      const { total, items } = await this.#fetch(source, text, known.length);
      // A service can supply less than it has announced
      const all = [...known, ...items];
      set({ found: { source, text, total: items.length ? total : all.length, items: all } });
    });
  }

  /**
   * @param {Array<{item: Record<string, unknown>}>} items
   * @param {{set: Function}} helpers
   * @returns {Promise<{keys: string[], problems: string[]}>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.sources.api.actions.import)
  async import(items, { set }) {
    const library = this.context.get(bibliograph.api.state.library);
    const { folder } = this.context.get(bibliograph.plugins.references.api.state.query);
    let result = null;
    await this.#work(set, async () => {
      result = await this.context.request("import_items", {
        library,
        body: { items: items.map(({ item }) => item), folder: folder ?? null }
      });
    });
    return result;
  }

  // Helpers

  /** @returns {qx.ui.container.Composite} the field for the search and what belongs to it */
  #createSearch() {
    const { state, actions } = bibliograph.plugins.sources.api;
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(5)).set({ padding: 5 });
    this.sourceBox = new qx.ui.form.SelectBox().set({ width: 220 });
    this.field = new qx.ui.form.TextField().set({ placeholder: this.tr("Title, names, DOI or ISBN") });
    const search = this.context.command({
      label: this.tr("Search"),
      when: { keys: [state.sources, state.busy], test: ({ sources, busy }) => sources.length > 0 && !busy },
      execute: async () => {
        const text = (this.field.getValue() ?? "").trim();
        const [selected] = this.sourceBox.getSelection();
        if (text && selected) {
          await this.context.call(actions.search, { source: selected.getModel(), text });
        }
      }
    });
    this.field.addListener("keypress", event => {
      if (event.getKeyIdentifier() === "Enter") {
        search.execute();
      }
    });
    const button = new qx.ui.form.Button(null, null, search);
    row.add(this.sourceBox);
    row.add(this.field, { flex: 1 });
    row.add(button);
    this.window.addOwnedQxObject(this.sourceBox, "source");
    this.window.addOwnedQxObject(this.field, "text");
    this.window.addOwnedQxObject(button, "search");
    return row;
  }

  /** @returns {qx.ui.table.Table} */
  #createTable() {
    this.model = new qx.ui.table.model.Simple();
    this.model.setColumns(
      [this.tr("Persons"), this.tr("Title"), this.tr("Year"), this.tr("Published in"), this.tr("Type")].map(String),
      ["creators", "title", "year", "publication", "type"]
    );
    // The order is that of the service, which has the best results first
    [0, 1, 2, 3, 4].forEach(column => this.model.setColumnSortable(column, false));
    this.table = new qx.ui.table.Table(this.model, {
      tableColumnModel: owner => new qx.ui.table.columnmodel.Resize(owner)
    }).set({ showCellFocusIndicator: false, statusBarVisible: false, decorator: null });
    const behavior = this.table.getTableColumnModel().getBehavior();
    Plugin.WIDTHS.forEach((width, column) => behavior.setWidth(column, width));
    const selection = this.table.getSelectionModel();
    selection.setSelectionMode(qx.ui.table.selection.Model.MULTIPLE_INTERVAL_SELECTION);
    selection.addListener("changeSelection", () => {
      const { state, actions } = bibliograph.plugins.sources.api;
      const items = this.context.get(state.found)?.items ?? [];
      const selected = [];
      selection.iterateSelection(row => selected.push(items[row]));
      this.context.call(actions.select, selected.filter(Boolean));
    });
    this.window.addOwnedQxObject(this.table, "table");
    return this.table;
  }

  /** @returns {qx.ui.container.Composite} the buttons below the table */
  #createButtons() {
    const { state, actions } = bibliograph.plugins.sources.api;
    const { editable } = bibliograph.plugins.references.api.state;
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(5)).set({ padding: 5 });
    const add = (id, options) => {
      const button = new qx.ui.form.Button(null, null, this.context.command(options));
      row.add(button);
      this.window.addOwnedQxObject(button, id);
    };
    add("import", {
      label: this.tr("Add to the library"),
      when: {
        keys: [state.selection, state.busy, editable],
        test: values => values.selection.length > 0 && !values.busy && values.editable
      },
      execute: () => this.importSelected()
    });
    add("open", {
      label: this.tr("Open page"),
      when: { keys: [state.selection], test: ({ selection }) => selection.length === 1 && Boolean(selection[0].url) },
      execute: () => {
        const [{ url }] = this.context.get(state.selection);
        // The address comes from another service
        if (/^https?:/.test(url)) {
          window.open(url, "_blank", "noopener");
        }
      }
    });
    add("more", {
      label: this.tr("More results"),
      when: {
        keys: [state.found, state.busy],
        test: ({ found, busy }) => Boolean(found) && found.items.length < found.total && !busy
      },
      execute: () => this.context.call(actions.more)
    });
    return row;
  }

  /**
   * Adds the selected results to the library and tells about it
   *
   * @returns {Promise<void>}
   */
  async importSelected() {
    const { state, actions } = bibliograph.plugins.sources.api;
    const { keys, problems } = await this.context.call(actions.import, this.context.get(state.selection));
    const lines = [this.tr("%1 items were added to the library.", keys.length)];
    if (problems.length) {
      lines.push("", ...problems);
    }
    await this.context.dialogs.alert(lines.join("\n"));
  }

  /**
   * @param {string} source
   * @param {string} text
   * @param {number} offset
   * @returns {Promise<{total: number, items: Array<Record<string, unknown>>}>}
   */
  #fetch(source, text, offset) {
    return this.context.request("search", { source, text, offset, limit: Plugin.PAGE_SIZE });
  }

  /**
   * Tells the interface that something is under way
   *
   * @param {Function} set
   * @param {() => Promise<void>} run
   * @returns {Promise<void>}
   */
  async #work(set, run) {
    set({ busy: true });
    try {
      await run();
    } finally {
      if (!this.context.signal.aborted) {
        set({ busy: false });
      }
    }
  }
}
