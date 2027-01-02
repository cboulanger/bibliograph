/* global URL, Blob */
/**
 * The client side: relations as text, queries, and the permanent addresses of items, which lead to `#item=<library>/<key>`.
 *
 * @ignore(Blob)
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  /** The query that was put into the window and not written by the user */
  #example = "";

  /**
   * @returns {Array<{id: string, widget: qx.ui.form.Button}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.relations.api.points.buttons)
  textButton() {
    const command = this.context.command({ label: this.tr("Edit as Turtle"), right: "edit", execute: () => this.editText() });
    return this.context.isVisitor ? [] : [{ id: "graph", widget: new qx.ui.form.Button(null, null, command) }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, section: string}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.queryMenu)
  queryButton() {
    const queries = new bibliograph.plugins.graph.QueryWindow();
    this.queries = queries;
    this.context.onStop(() => queries.destroy());
    const handlers = {
      example: id => this.showExample(id),
      run: text => this.#run(text).catch(() => {}), // The window shows the error
      openItem: ({ library, key }) => this.#openItem(library, key),
      openEntry: ({ pids, libraries }) => this.#showEntry(pids, libraries),
      // The address comes from data that others have entered
      openPage: address => /^https?:/.test(address) && window.open(address, "_blank", "noopener"),
      save: file => Plugin.#save(file)
    };
    Object.entries(handlers).forEach(([name, handle]) => {
      queries.addListener(name, event => this.#attempt(() => handle(event.getData())));
    });
    const open = this.context.command({
      label: this.tr("Query the graph"),
      icon: "@BootstrapIcons/diagram-3/16",
      execute: () => queries.open()
    });
    const button = new qx.ui.menu.Button(null, null, open);
    button.addOwnedQxObject(queries, "window");
    // Queries can be hard work for the server
    return this.context.isVisitor ? [] : [{ id: "graph", widget: button, section: "all" }];
  }

  /**
   * @param {{libraries: Array<{id: string, name: string, right: string}>, library: string|null, user: {is_admin: boolean}|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.libraries, bibliograph.api.state.library, bibliograph.api.state.user)
  showLibraries({ libraries, library, user }) {
    const managed = libraries.filter(({ right }) => right === "manage" || (user?.is_admin && right !== "visit"));
    this.queries.showLibraries(libraries, library, managed.map(({ id }) => id));
  }

  /** Opens the item in the address of the page, now and when the address changes */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchAddress() {
    const open = () => this.#attempt(() => this.#openAddress());
    window.addEventListener("hashchange", open, { signal: this.context.signal });
    open();
  }

  /**
   * Lets the user edit the relations of the item in the editor as text
   *
   * @returns {Promise<void>}
   */
  async editText() {
    const { state, actions } = bibliograph.plugins.references.api;
    const item = this.context.get(state.item);
    if (!item) {
      return;
    }
    const { key } = item;
    const library = this.context.get(bibliograph.api.state.library);
    const { text, statements: from } = await this.context.request("write_text", { library, key });
    const read = changed => this.context.request("read_text", { library, key, body: { text: changed } });
    const dialog = new bibliograph.plugins.graph.TextWindow(read);
    qx.core.Id.getQxObject("application/workspace/references").addOwnedQxObject(dialog, "relations-text");
    const stop = () => dialog.cancel();
    this.context.signal.addEventListener("abort", stop);
    const to = await dialog.edit({ text });
    this.context.signal.removeEventListener("abort", stop);
    if (to) {
      await this.context.call(actions.edit, { key, parts: { statements: { from, to } } });
    }
  }

  /**
   * Puts a ready-made query into the window. If the selected item has a linked name, it is about this person
   *
   * @param {string} id
   * @returns {Promise<void>}
   */
  async showExample(id) {
    const field = this.queries.getQxObject("text");
    const present = (field.getValue() ?? "").trim();
    if (present && present !== this.#example && !(await this.context.dialogs.confirm(this.tr("Replace your query?")))) {
      return;
    }
    const item = this.context.get(bibliograph.plugins.references.api.state.item);
    const person = item?.creators.find(({ pids }) => pids.length)?.pids[0];
    const query = bibliograph.plugins.graph.Examples.get(id, person);
    this.queries.showText(query);
    this.queries.showQuery();
    this.#example = query.trim();
  }

  /** Shows the pages of other plugins in the window */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchPages() {
    const { points } = bibliograph.plugins.graph.api;
    this.context.fill(points.queryPages, this.queries, { container: this.queries.getQxObject("pages") });
    this.context.watch(points.queryPages, pages => this.queries.watchPages(pages));
  }

  /**
   * @param {string} text
   * @returns {Promise<{count: number}>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.graph.api.actions.ask)
  async ask(text) {
    this.queries.showText(text);
    this.#example = text.trim();
    const { rows } = await this.#run(text);
    return { count: rows.length };
  }

  /**
   * Shows the answer to a query in the window
   *
   * @param {string} text
   * @returns {Promise<bibliograph.plugins.graph.QueryWindow.Results>}
   * @throws {Error} if the query is wrong or needs too much. The window shows the message too
   */
  async #run(text) {
    const libraries = this.queries.getLibraries();
    try {
      if (!libraries.length) {
        throw new Error(this.tr("Choose a library."));
      }
      this.queries.showWaiting(libraries);
      const isPrivate = this.queries.isPrivate();
      const body = { libraries, text, private: isPrivate };
      const results = await this.context.request("query", { body }, { signal: this.context.signal });
      this.queries.showResults(results, isPrivate);
      return results;
    } catch (error) {
      if (!this.context.signal.aborted) {
        this.queries.showError(error.message);
      }
      throw error;
    }
  }

  /**
   * Shows the item that the address of the page names, and removes it from the address, because users go on to others
   *
   * @returns {Promise<void>}
   */
  async #openAddress() {
    const [, library, key] = /^([\w-]+)\/([\w-]+)$/.exec(bibliograph.api.takeFromAddress("id") ?? "") ?? [];
    if (key) {
      await this.#openItem(library, key);
    }
  }

  /**
   * @param {string} library
   * @param {string} key
   * @returns {Promise<void>}
   */
  async #openItem(library, key) {
    const { state, actions } = bibliograph.api;
    if (library !== this.context.get(state.library)) {
      await this.context.call(actions.openLibrary, library);
    }
    await this.context.call(bibliograph.plugins.references.api.actions.select, [key]);
  }

  /**
   * Lets the browser save a file
   *
   * @param {{name: string, type: string, text: string}} file
   */
  static #save({ name, type, text }) {
    const url = URL.createObjectURL(new Blob([text], { type }));
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 60000);
  }

  /**
   * Shows all items with a person or the like, in the open library if it was searched
   *
   * @param {string[]} pids
   * @param {string[]} libraries those that were searched
   * @returns {Promise<void>}
   */
  async #showEntry(pids, libraries) {
    const { state, actions } = bibliograph.api;
    if (!libraries.includes(this.context.get(state.library))) {
      await this.context.call(actions.openLibrary, libraries[0]);
    }
    // The server accepts only so many
    await this.context.call(bibliograph.plugins.references.api.actions.show, { pids: pids.slice(0, 20) });
  }

  /**
   * Runs something that the user has started, and shows errors
   *
   * @param {() => unknown} run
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
