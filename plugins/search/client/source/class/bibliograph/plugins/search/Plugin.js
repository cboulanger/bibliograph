/**
 * The client side: the search field in the toolbar, the window with results from all libraries, and the saved searches in the
 * tree of folders.
 *
 * @asset(qx/icon/${qx.icontheme}/16/actions/edit-find.png)
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.search.api.state;

  /** The window with the results from all libraries shows this many items */
  static SHOWN_RESULTS = 500;

  // Interface

  /** The saved searches as entries in the tree of folders */
  #entries = new qx.data.Array();

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.toolbarEnd)
  searchBox() {
    const { actions } = bibliograph.plugins.search.api;
    const { query } = bibliograph.plugins.references.api.state;
    this.box = new bibliograph.plugins.search.SearchBox();
    this.box.addListener("find", event => this.#attempt(() => this.context.call(actions.find, event.getData())));
    this.box.addListener("findInAll", event => this.#attempt(() => this.context.call(actions.findInAll, event.getData())));
    this.box.addListener("clear", () => {
      if (this.context.get(query).search) {
        this.#attempt(() => this.context.call(actions.find, ""));
      }
    });
    this.window = this.box.getQxObject("window");
    this.window.addListener("openResult", event => this.#attempt(() => this.#openResult(event.getData())));
    this.context.onStop(() => this.window.destroy());
    return [{ id: "search", widget: this.box }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.table.Table, widths: Array<number|string>}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.preferences.api.points.layout)
  layout() {
    const { WIDTHS } = bibliograph.plugins.search.ResultsWindow;
    return [{ id: "search.results", widget: this.window.getQxObject("table"), widths: WIDTHS }];
  }

  /**
   * @returns {Array<{id: string, entries: qx.data.Array}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.folders.api.points.entries)
  savedSearches() {
    this.context.onStop(() => this.#entries.dispose());
    return [{ id: "search", entries: this.#entries }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.folders.api.points.menu)
  folderActions() {
    const { state, actions } = bibliograph.plugins.search.api;
    const { query } = bibliograph.plugins.references.api.state;
    const remove = this.context.command({
      label: this.tr("Delete search"),
      right: "edit",
      when: { keys: [query, state.saved], test: () => Boolean(this.#openSearch()) },
      execute: async () => {
        const { id, name } = this.#openSearch();
        if (await this.context.dialogs.confirm(this.tr("Delete the search “%1”?", name))) {
          await this.context.call(actions.remove, id);
        }
      }
    });
    return [
      { id: "search-save", widget: this.#createSaveButton() },
      { id: "search-delete", widget: new qx.ui.menu.Button(null, null, remove) }
    ];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.basic.Label, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.location)
  location() {
    this.label = new qx.ui.basic.Label();
    return [{ id: "search", widget: this.label, order: 100 }];
  }

  /**
   * @returns {Array<{id: string, order: number, part: bibliograph.AddressPart, open: Function}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.address)
  addressParts() {
    const { query } = bibliograph.plugins.references.api.state;
    const part = new bibliograph.AddressPart();
    this.context.bind(query, part, "value", { converter: ({ search }) => search ?? null });
    const open = async text => {
      if ((text ?? "").trim() !== (this.context.get(query).search ?? "")) {
        await this.context.call(bibliograph.plugins.search.api.actions.find, text ?? "");
      }
    };
    return [{ id: "search", order: 50, part, open }];
  }

  /** Fills the menu beside the search field */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  createSearchMenu() {
    const { searchMenu } = bibliograph.plugins.search.api.points;
    const menu = this.context.fillMenu(searchMenu, this.box.getQxObject("find"), { sections: [{ id: "scope" }, { id: "saved" }] });
    const here = this.context.command({ label: this.tr("In this library"), right: "visit", execute: () => this.box.search() });
    const all = this.context.command({ label: this.tr("In all libraries"), execute: () => this.box.searchInAll() });
    menu.setOwn([
      { id: "search-here", widget: new qx.ui.menu.Button(null, null, here), section: "scope" },
      { id: "search-all", widget: new qx.ui.menu.Button(null, null, all), section: "scope" },
      ...(this.context.isVisitor ? [] : [{ id: "search-save", widget: this.#createSaveButton(), section: "saved" }])
    ]);
  }

  // State

  /**
   * @param {{libraries: Array<{id: string, name: string}>, library: string|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.libraries, bibliograph.api.state.library)
  showLibrary({ libraries, library }) {
    this.box.showLibrary(libraries.find(({ id }) => id === library)?.name ?? null);
  }

  /**
   * @param {{library: string|null, right: string|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<Array<{id: string, name: string, text: string}>>|Array<never>}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.search.api.state.saved, [
    bibliograph.api.state.library,
    bibliograph.api.state.right,
    bibliograph.plugins.search.api.state.revision
  ])
  loadSaved({ library, right }, { signal }) {
    // The searches belong to the members
    return library && right !== "visit" ? this.context.request("list_searches", { library }, { signal }) : [];
  }

  /**
   * @param {{query: {search?: string}}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.references.api.state.query)
  showQuery({ query }) {
    this.box.getQxObject("text").setValue(query.search ?? "");
    this.label.setValue(query.search ? `› “${query.search}”` : "");
  }

  /**
   * @param {{saved: Array<{id: string, name: string}>}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.search.api.state.saved)
  showSaved({ saved }) {
    const entries = saved.map(({ id, name, text }) => ({
      id: `search-${id}`,
      label: name,
      icon: "icon/16/actions/edit-find.png",
      query: { search: text }
    }));
    this.#entries.replace(entries);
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
    const rows = items.map(item => ({ ...item, library: names.get(item.library), libraryId: item.library }));
    const total = libraries.reduce((sum, library) => sum + library.total, 0);
    const lines = [
      total > items.length ?
        this.tr("%1 items were found. These are the first %2.", total, items.length) :
        this.tr("%1 items were found.", total),
      ...libraries.filter(({ problem }) => problem).map(({ name, problem }) => `${name}: ${problem}`)
    ];
    this.window.showResults(rows, lines);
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
      const { folder, trashed, among } = this.context.get(state.query);
      await this.context.call(actions.show, {
        ...(folder ? { folder } : {}),
        ...(trashed ? { trashed } : {}),
        ...(among ? { among } : {}),
        ...(search ? { search } : {})
      });
      this.#showTable();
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
    this.window.open();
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

  /** @returns {qx.ui.menu.Button} saves the search that the table shows */
  #createSaveButton() {
    const { query } = bibliograph.plugins.references.api.state;
    const command = this.context.command({
      label: this.tr("Save search"),
      right: "edit",
      when: { keys: [query], test: values => Boolean(values.query.search) },
      execute: () => this.askForName()
    });
    return new qx.ui.menu.Button(null, null, command);
  }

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

  /** @returns {{id: string, name: string, text: string}|undefined} the saved search that the table shows */
  #openSearch() {
    const { search, folder, trashed, among } = this.context.get(bibliograph.plugins.references.api.state.query);
    const saved = this.context.get(bibliograph.plugins.search.api.state.saved);
    return folder || trashed || among ? undefined : saved.find(({ text }) => text === search);
  }

  /**
   * Opens a result in its library, and closes the window, which would cover it
   *
   * @param {{key: string, libraryId: string}} row
   * @returns {Promise<void>}
   */
  async #openResult({ key, libraryId }) {
    const { actions } = bibliograph.plugins.references.api;
    await this.context.call(bibliograph.api.actions.openLibrary, libraryId);
    await this.context.call(actions.show, {});
    await this.context.call(actions.select, [key]);
    this.window.close();
    this.#showTable();
  }

  /** Brings the table to the front, if there are other pages */
  #showTable() {
    const workspace = qx.core.Id.getQxObject("application/workspace");
    workspace.setSelection([workspace.getQxObject("references")]);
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
