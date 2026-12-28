/**
 * The client side: a window to ask services which items cite each other. It opens from the menu of the table and from the pages
 * "Citing" and "Cited by" of the editor.
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.citation_data.api.state;

  /** The server asks for no more items at once */
  static MAX_ITEMS = 500;

  /** The server stores no more relations at once */
  static BATCH_SIZE = 200;

  // Interface

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.itemMenu)
  itemActions() {
    const { state } = bibliograph.plugins.citation_data.api;
    const { info, editable, selection } = bibliograph.plugins.references.api.state;
    this.window = new bibliograph.plugins.citation_data.Window({
      find: this.context.command({
        label: this.tr("Find citations"),
        when: {
          keys: [selection, info, editable, state.sources, state.progress],
          test: values => Plugin.#isPossible(values) && values.sources.length > 0 && !values.progress
        },
        execute: () => this.findCitations()
      }),
      add: this.context.command({
        label: this.tr("Add the selected relations"),
        when: {
          keys: [state.found, bibliograph.api.state.library, editable, state.progress],
          test: ({ found, library, editable: isEditable, progress }) =>
            Boolean(found?.links.length) && found.library === library && isEditable && !progress
        },
        execute: () => this.addSelected()
      })
    });
    this.context.onStop(() => this.window.destroy());
    const button = new qx.ui.menu.Button(null, null, this.#openCommand(this.tr("Find citations …")));
    button.addOwnedQxObject(this.window, "window");
    return [{ id: "citation_data", widget: button, order: 20 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, section: string, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.toolsMenu)
  tools() {
    const button = new qx.ui.menu.Button(null, null, this.#openCommand(this.tr("Find citations …")));
    return [{ id: "citation_data", widget: button, section: "items", order: 20 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.form.Button}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.citation_links.api.points.citingButtons)
  citingButtons() {
    return this.#pageButtons();
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.form.Button}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.citation_links.api.points.citedByButtons)
  citedByButtons() {
    return this.#pageButtons();
  }

  // State

  /**
   * @param {{user: Record<string, unknown>|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<Array<{id: string, label: string}>>|Array<never>}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.citation_data.api.state.sources, [bibliograph.api.state.user])
  loadSources({ user }, { signal }) {
    return user ? this.context.request("list_sources", {}, { signal }) : [];
  }

  /**
   * @param {{sources: Array<{id: string, label: string}>}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.citation_data.api.state.sources)
  showSources({ sources }) {
    this.window.showSources(sources);
  }

  /**
   * @param {{selection: string[], item: {key: string}|null}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.plugins.references.api.state.selection,
    bibliograph.plugins.references.api.state.item,
    bibliograph.plugins.references.api.state.info
  )
  showSubject({ selection, item, info }) {
    const count = selection.length;
    const titles = Object.keys(info?.schema.fields ?? {}).filter(
      name => name === "title" || info.schema.fields[name].base === "title"
    );
    const title = item && titles.map(name => item.fields[name]).find(Boolean);
    const several = count > Plugin.MAX_ITEMS ?
      this.tr("%1 items are selected. Please select at most %2.", count, Plugin.MAX_ITEMS) :
      this.tr("Selected items: %1", count);
    this.window.getQxObject("subject").setValue(title || several);
  }

  /**
   * @param {{progress: string}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.citation_data.api.state.progress)
  showProgress({ progress }) {
    if (progress) {
      this.window.showMessage(progress);
    }
  }

  /**
   * @param {{found: Record<string, unknown>|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.citation_data.api.state.found)
  showFound({ found }) {
    if (!found) {
      return;
    }
    this.window.showLinks(found.links);
    const own = found.links.filter(({ cited }) => cited.key).length;
    const texts = [
      this.tr("New citations between items of the library: %1.", own),
      found.present && this.tr("The library has %1 already.", found.present),
      this.tr("Publications that are not in the library: %1 are cited, %2 cite.", found.cited_elsewhere, found.citing_elsewhere),
      found.links.length > own && this.tr("Select those that you want to add with their address."),
      found.unknown && this.tr("Items without a DOI or another suitable identifier: %1.", found.unknown),
      ...found.problems
    ];
    this.window.showMessage(texts.filter(Boolean).join(" "));
  }

  // Actions

  /**
   * @param {{source: string, items: string[]}} wanted
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.citation_data.api.actions.find)
  async find({ source, items }, { set }) {
    const library = this.context.get(bibliograph.api.state.library);
    set({ found: null });
    await this.#work(set, this.tr("Reading the library …"), async () => {
      const { job } = await this.context.request("search", { library, body: { source, items } });
      const found = await this.context.waitForJob(job, ({ done, total }) => {
        if (total) {
          set({ progress: this.tr("Asking the service: %1 of %2 items", done, total).toString() });
        }
      });
      set({ found });
    });
  }

  /**
   * @param {bibliograph.plugins.citation_data.Window.Link[]} links
   * @param {{set: Function}} helpers
   * @returns {Promise<{added: number, problems: string[]}>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.citation_data.api.actions.add)
  async add(links, { set }) {
    const found = this.context.get(bibliograph.plugins.citation_data.api.state.found);
    const result = { added: 0, problems: [] };
    await this.#work(set, this.tr("Adding the relations …"), async () => {
      for (let start = 0; start < links.length; start += Plugin.BATCH_SIZE) {
        const body = { links: links.slice(start, start + Plugin.BATCH_SIZE) };
        const { added, problems } = await this.context.request("add_relations", { library: found.library, body });
        result.added += added;
        result.problems.push(...problems);
      }
      set({ found: { ...found, links: found.links.filter(link => !links.includes(link)), present: found.present + result.added } });
    });
    return result;
  }

  /**
   * Asks the chosen service about the selected items
   *
   * @returns {Promise<void>}
   */
  async findCitations() {
    const source = this.window.getSource();
    const items = this.context.get(bibliograph.plugins.references.api.state.selection);
    this.window.showLinks([]);
    await this.#attempt(() => this.context.call(bibliograph.plugins.citation_data.api.actions.find, { source, items }));
  }

  /**
   * Adds the relations that are selected in the window, and tells about it
   *
   * @returns {Promise<void>}
   */
  async addSelected() {
    const links = this.window.getSelectedLinks();
    if (!links.length) {
      this.window.showMessage(this.tr("Please select the relations that you want to add."));
      return;
    }
    await this.#attempt(async () => {
      const { added, problems } = await this.context.call(bibliograph.plugins.citation_data.api.actions.add, links);
      this.window.showMessage([this.tr("Relations that were added: %1.", added), ...problems].join(" "));
    });
  }

  // Helpers

  /**
   * @param {{selection: string[], info: {schema: {statements: boolean}}|null, editable: boolean}} state
   * @returns {boolean} whether the selected items can get relations
   */
  static #isPossible({ selection, info, editable }) {
    return selection.length > 0 && selection.length <= Plugin.MAX_ITEMS && editable && Boolean(info?.schema.statements);
  }

  /** @returns {Array<{id: string, widget: qx.ui.form.Button}>} a button for one of the pages with citations */
  #pageButtons() {
    return [{ id: "citation_data", widget: new qx.ui.form.Button(null, null, this.#openCommand(this.tr("Find citations …"))) }];
  }

  /**
   * @param {string} label
   * @returns {qx.ui.command.Command} opens the window
   */
  #openCommand(label) {
    const { info, editable, selection } = bibliograph.plugins.references.api.state;
    return this.context.command({
      label,
      when: { keys: [selection, info, editable], test: values => Plugin.#isPossible(values) },
      execute: () => this.window.open()
    });
  }

  /**
   * Runs something that the user has started, and shows errors in the window
   *
   * @param {() => Promise<unknown>} run
   * @returns {Promise<void>}
   */
  async #attempt(run) {
    try {
      await run();
    } catch (error) {
      if (!this.context.signal.aborted) {
        this.window.showMessage(error.message);
      }
    }
  }

  /**
   * Tells the interface that something is under way
   *
   * @param {Function} set
   * @param {string} progress
   * @param {() => Promise<void>} run
   * @returns {Promise<void>}
   */
  async #work(set, progress, run) {
    set({ progress: progress.toString() });
    try {
      await run();
    } finally {
      if (!this.context.signal.aborted) {
        set({ progress: "" });
      }
    }
  }
}
