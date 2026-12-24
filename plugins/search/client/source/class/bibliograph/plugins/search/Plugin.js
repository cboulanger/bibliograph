/**
 * The client side: the search field, the results from all libraries, and the saved searches.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.search.Plugin" })
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.search.api.state;

  /** The page with the results from all libraries shows this many items */
  static SHOWN_RESULTS = 500;

  // Interface

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.sidebar)
  searchBox() {
    const { actions } = bibliograph.plugins.search.api;
    const { query } = bibliograph.plugins.references.api.state;
    const box = new qx.ui.container.Composite(new qx.ui.layout.VBox(4));
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.Flow(4, 4));
    this.field = new qx.ui.form.TextField().set({
      placeholder: this.tr("Search"),
      toolTipText: this.tr("For example: smith \"open access\" year:1990-1999 -tag:read")
    });
    box.add(this.field);
    box.add(buttons);
    box.addOwnedQxObject(this.field, "text");
    const isSearch = { keys: [query], test: values => Boolean(values.query.search) };
    const find = this.context.command({ execute: () => this.context.call(actions.find, this.field.getValue() ?? "") });
    this.field.addListener("keypress", event => {
      if (event.getKeyIdentifier() === "Enter") {
        find.execute();
      }
    });
    const add = (id, options) => {
      const button = new qx.ui.form.Button(null, null, this.context.command(options));
      buttons.add(button);
      box.addOwnedQxObject(button, id);
    };
    add("clear", { label: this.tr("Clear"), when: isSearch, execute: () => this.context.call(actions.find, "") });
    add("all", {
      label: this.tr("In all libraries"),
      execute: () => this.context.call(actions.findInAll, this.field.getValue() ?? "")
    });
    add("save", { label: this.tr("Save search"), right: "edit", when: isSearch, execute: () => this.askForName() });
    return [{ id: "search", widget: box, order: -20 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.sidebar)
  savedSearches() {
    this.panel = new qx.ui.container.Composite(new qx.ui.layout.VBox(4));
    this.panel.add(new qx.ui.basic.Label(this.tr("Saved searches")));
    this.list = new qx.ui.form.List().set({ maxHeight: 120, height: 80, selectionMode: "single" });
    // A click on the selected search runs it again
    this.list.addListener("tap", () => this.#runSaved());
    this.panel.add(this.list);
    this.panel.addOwnedQxObject(this.list, "list");
    const remove = this.context.command({
      label: this.tr("Delete search"),
      right: "edit",
      execute: async () => {
        const saved = this.#selectedSearch();
        if (saved && (await this.context.dialogs.confirm(this.tr("Delete the search “%1”?", saved.name)))) {
          await this.context.call(bibliograph.plugins.search.api.actions.remove, saved.id);
        }
      }
    });
    const button = new qx.ui.form.Button(null, null, remove).set({ alignX: "left", allowGrowX: false });
    this.panel.add(button);
    this.panel.addOwnedQxObject(button, "delete");
    return [{ id: "search-saved", widget: this.panel }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.tabview.Page, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.workspace)
  pages() {
    this.page = new qx.ui.tabview.Page(this.tr("All libraries"));
    this.page.setLayout(new qx.ui.layout.VBox(5));
    this.summary = new qx.ui.basic.Label(this.tr("Enter something in the search field.")).set({ rich: true, padding: 5 });
    this.page.add(this.summary);
    this.model = new qx.ui.table.model.Simple();
    this.model.setColumns(
      [this.tr("Library"), this.tr("Persons"), this.tr("Title"), this.tr("Year"), this.tr("Published in")].map(String),
      ["library", "creators", "title", "year", "publication"]
    );
    const table = new qx.ui.table.Table(this.model, {
      tableColumnModel: owner => new qx.ui.table.columnmodel.Resize(owner)
    }).set({ showCellFocusIndicator: false, statusBarVisible: false, decorator: null });
    const behavior = table.getTableColumnModel().getBehavior();
    ["1*", "2*", "3*", 60, "2*"].forEach((width, column) => behavior.setWidth(column, width));
    table.addListener("cellDbltap", event => this.#attempt(() => this.#openResult(event.getRow())));
    this.page.add(table, { flex: 1 });
    this.page.addOwnedQxObject(this.summary, "summary");
    this.page.addOwnedQxObject(table, "table");
    return [{ id: "search-all", widget: this.page, order: 10 }];
  }

  // State

  /**
   * @param {{library: string|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<Array<{id: string, name: string, text: string}>>|Array<never>}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.search.api.state.saved, [
    bibliograph.api.state.library,
    bibliograph.plugins.search.api.state.revision
  ])
  loadSaved({ library }, { signal }) {
    return library ? this.context.request("list_searches", { library }, { signal }) : [];
  }

  /**
   * @param {{query: {search?: string}}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.references.api.state.query)
  showQuery({ query }) {
    this.field.setValue(query.search ?? "");
  }

  /**
   * @param {{saved: Array<{id: string, name: string}>}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.search.api.state.saved)
  showSaved({ saved }) {
    this.list.removeAll().forEach(item => item.destroy());
    saved.forEach(({ id, name }) => this.list.add(new qx.ui.form.ListItem(name, null, id)));
    this.panel.setVisibility(saved.length ? "visible" : "excluded");
  }

  /**
   * @param {{results: {libraries: Array<{id: string, name: string, total: number, problem: string}>,
   *   items: Array<Record<string, string>>}|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.search.api.state.results)
  showResults({ results }) {
    if (!results) {
      return;
    }
    const { libraries, items } = results;
    const names = new Map(libraries.map(({ id, name }) => [id, name]));
    this.model.setDataAsMapArray(items.map(item => ({ ...item, library: names.get(item.library), libraryId: item.library })), true);
    const total = libraries.reduce((sum, library) => sum + library.total, 0);
    const lines = [
      total > items.length ?
        this.tr("%1 items were found. These are the first %2.", total, items.length) :
        this.tr("%1 items were found.", total),
      ...libraries.filter(({ problem }) => problem).map(({ name, problem }) => `${name}: ${problem}`)
    ];
    this.summary.setValue(lines.map(line => qx.bom.String.escape(String(line))).join("<br>"));
  }

  // Actions

  /**
   * @param {string} text
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.search.api.actions.find)
  async find(text) {
    const { state, actions } = bibliograph.plugins.references.api;
    const search = text.trim();
    const library = this.context.get(bibliograph.api.state.library);
    if (search && library) {
      // Reports mistakes before the table changes
      await this.context.request("check_search", { library, search });
    }
    if (library === this.context.get(bibliograph.api.state.library)) {
      const { folder, trashed } = this.context.get(state.query);
      await this.context.call(actions.show, {
        ...(folder ? { folder } : {}),
        ...(trashed ? { trashed } : {}),
        ...(search ? { search } : {})
      });
      this.#bringToFront("references");
    }
  }

  /**
   * @param {string} text
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.search.api.actions.findInAll)
  async findInAll(text, { set }) {
    set({ results: await this.context.request("search_all", { search: text, limit: Plugin.SHOWN_RESULTS }) });
    this.#bringToFront("search-all");
  }

  /**
   * @param {{name: string, text: string}} search
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.search.api.actions.save)
  async save(search) {
    await this.context.request("save_search", { library: this.context.get(bibliograph.api.state.library), body: search });
  }

  /**
   * @param {string} id
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.search.api.actions.remove)
  async remove(id) {
    await this.context.request("delete_search", { library: this.context.get(bibliograph.api.state.library), search: id });
  }

  /**
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.plugins.search.api.actions.reload)
  reload({ set }) {
    set({ revision: this.context.get(bibliograph.plugins.search.api.state.revision) + 1 });
  }

  // Events

  /**
   * @param {{library: string}} event
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.plugins.search.api.events.savedChanged)
  async noticeChange({ library }) {
    if (library === this.context.get(bibliograph.api.state.library)) {
      await this.context.call(bibliograph.plugins.search.api.actions.reload);
    }
  }

  /**
   * Changes may have been missed while there was no connection
   *
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  async reloadAll() {
    await this.context.call(bibliograph.plugins.search.api.actions.reload);
  }

  // Helpers

  /**
   * @returns {Promise<void>}
   */
  async askForName() {
    const text = this.context.get(bibliograph.plugins.references.api.state.query).search;
    const name = await this.context.dialogs.prompt(this.tr("Name of the search"), { value: text });
    if (name) {
      await this.context.call(bibliograph.plugins.search.api.actions.save, { name, text });
    }
  }

  /** @returns {{id: string, name: string, text: string}|undefined} */
  #selectedSearch() {
    const id = this.list.getSelection()[0]?.getModel();
    return this.context.get(bibliograph.plugins.search.api.state.saved).find(saved => saved.id === id);
  }

  /** Runs the selected search in the whole library */
  #runSaved() {
    const saved = this.#selectedSearch();
    if (saved) {
      const { show } = bibliograph.plugins.references.api.actions;
      this.#attempt(async () => {
        await this.context.call(show, { search: saved.text });
        this.#bringToFront("references");
      });
    }
  }

  /**
   * Opens a result in its library
   *
   * @param {number} row
   * @returns {Promise<void>}
   */
  async #openResult(row) {
    const { key, libraryId } = this.model.getRowDataAsMap(row);
    const { actions } = bibliograph.plugins.references.api;
    await this.context.call(bibliograph.api.actions.openLibrary, libraryId);
    await this.context.call(actions.show, {});
    await this.context.call(actions.select, [key]);
    this.#bringToFront("references");
  }

  /**
   * @param {string} id a page of the workspace
   */
  #bringToFront(id) {
    const workspace = qx.core.Id.getQxObject("application/workspace");
    workspace.setSelection([workspace.getQxObject(id)]);
  }

  /**
   * Runs something that the user has started, and shows errors
   *
   * @param {() => Promise<unknown>} run
   * @returns {Promise<void>}
   */
  async #attempt(run) {
    try {
      await run();
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }
}
